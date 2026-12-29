"""The analysis pipeline as a LangGraph graph.

parse, then index + overview + six review checks side by side, then quote checking, then a second look.
arXiv papers start with a download and get one more check, for strengths.
"""

import logging
import operator
import re
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from ..db import Database
from ..llm.client import LLMClient, LLMUnavailable
from ..llm.providers import Provider
from ..papers.arxiv import ArxivPaper
from ..papers.parser import ParsedPaper, parse_pdf
from ..retrieval.store import PassageStore
from .checks import CHECKS, SEVERITIES, STRENGTHS, CheckResult, Finding, Strength
from .checks.claims import check_claims
from .checks.clarity import check_clarity
from .checks.methodology import check_methodology
from .checks.numbers import check_numbers
from .checks.references import check_references
from .checks.sections import check_sections
from .checks.strengths import find_strengths, without_conflicts
from .evidence import locate
from .overview import Overview, check_quotes, write_overview
from .second_look import one_per_line, second_look

log = logging.getLogger(__name__)

# When two checks make the same point, the second look keeps the first, so general checks come last.
BY_FOCUS = ("sections", "references", "numbers", "methodology", "claims", "clarity")

STEPS = [
    ("parse", "Reading the pages"),
    ("index", "Making the paper searchable"),
    ("overview", "Writing the overview"),
    *CHECKS,
    ("verify", "Checking every quote against its page"),
    ("second_look", "Taking a second look at each issue"),
]
ARXIV_STEPS = [("fetch", "Getting the PDF from arXiv"), *STEPS]
ARXIV_STEPS.insert(ARXIV_STEPS.index(CHECKS[-1]) + 1, STRENGTHS)

# Downloads and checks a PDF, and returns its page count.
Fetch = Callable[[ArxivPaper, Path], int]


class State(TypedDict, total=False):
    analysis_id: str
    pdf_path: Path
    filename: str
    arxiv: ArxivPaper
    paper: ParsedPaper
    overview: Overview
    provider: Provider
    shortened: bool
    # Filled by several steps at once, so their entries are merged.
    checks: Annotated[dict[str, CheckResult], operator.or_]
    failed_checks: Annotated[dict[str, str], operator.or_]
    findings: list[Finding]
    strengths: list[Strength]
    quotes: dict
    removed_quotes: int
    report: dict


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def build_graph(
    db: Database, llm: LLMClient, store: PassageStore, reviewer: LLMClient, editor: LLMClient, fetch: Fetch | None = None
):
    """`llm` writes the overview, `reviewer` runs the checks and `editor` takes the second look.

    With `fetch`, the graph is for arXiv papers.
    """

    def provider_watcher(analysis_id: str, step: str) -> Callable[[Provider, str | None], None]:
        def show(provider: Provider, problem: str | None) -> None:
            detail = f"Using {provider.label}" if not problem else f"{problem}. Trying {provider.label}"
            db.set_step(analysis_id, step, "running", detail)

        return show

    def get_pdf(state: State) -> State:
        analysis_id = state["analysis_id"]
        db.set_step(analysis_id, "fetch", "running")
        page_count = fetch(state["arxiv"], state["pdf_path"])
        db.set_page_count(analysis_id, page_count)
        db.set_step(analysis_id, "fetch", "done", _plural(page_count, "page"))
        return {}

    def parse(state: State) -> State:
        analysis_id = state["analysis_id"]
        db.set_step(analysis_id, "parse", "running")
        paper = parse_pdf(state["pdf_path"], fallback_title=Path(state["filename"]).stem)
        if fetch:
            # arXiv knows the title for certain. The parser has to guess it from the first page.
            paper = paper.model_copy(update={"title": state["arxiv"].title})
        db.save_paper(analysis_id, paper.title, paper.model_dump_json())
        parts = [_plural(len(paper.pages), "page"), _plural(len(paper.sections), "section")]
        if paper.tables:
            parts.append(_plural(len(paper.tables), "table"))
        db.set_step(analysis_id, "parse", "done", ", ".join(parts))
        return {"paper": paper}

    def index(state: State) -> State:
        analysis_id = state["analysis_id"]
        db.set_step(analysis_id, "index", "running")
        try:
            passages = store.ensure(analysis_id, state["paper"])
            db.set_step(analysis_id, "index", "done", _plural(len(passages), "passage"))
        except Exception:
            # The report doesn't need the index, and the chat builds it again when it's missing.
            log.exception("Indexing %s failed", analysis_id)
            db.set_step(analysis_id, "index", "failed", "Will try again when you open the chat")
        return {}

    def overview(state: State) -> State:
        analysis_id = state["analysis_id"]
        result, provider, shortened = write_overview(state["paper"], llm, provider_watcher(analysis_id, "overview"))
        db.set_step(analysis_id, "overview", "done", f"Written by {provider.label}")
        return {"overview": result, "provider": provider, "shortened": shortened}

    def checker(key: str, run: Callable[[ParsedPaper, Callable], CheckResult]):
        def check(state: State) -> State:
            """A check that can't run is reported as such. It never costs the reader the rest of the report."""
            analysis_id = state["analysis_id"]
            db.set_step(analysis_id, key, "running")
            try:
                result = run(state["paper"], provider_watcher(analysis_id, key))
            except LLMUnavailable as error:
                reason = str(error)
            except Exception:
                log.exception("The %s check failed on %s", key, analysis_id)
                reason = "Something went wrong in this check."
            else:
                db.set_step(analysis_id, key, "done", result.note)
                return {"checks": {key: result}}
            db.set_step(analysis_id, key, "failed", reason)
            return {"failed_checks": {key: reason}}

        return check

    def verify(state: State) -> State:
        analysis_id = state["analysis_id"]
        db.set_step(analysis_id, "verify", "running")
        overview, kept, dropped = check_quotes(state["overview"], state["paper"])
        pages = {page.number: page.text for page in state["paper"].pages}
        findings: list[Finding] = []
        removed = 0
        for key in BY_FOCUS:
            for finding in state.get("checks", {}).get(key, CheckResult()).findings:
                if finding.quote is None:
                    findings.append(finding)
                    continue
                if found := locate(finding.quote, finding.page or 0, pages):
                    findings.append(finding.model_copy(update=found.model_dump()))
                else:
                    removed += 1
        strengths: list[Strength] = []
        for strength in state.get("checks", {}).get("strengths", CheckResult()).strengths:
            if found := locate(strength.quote, strength.page, pages):
                strengths.append(strength.model_copy(update=found.model_dump()))
            else:
                removed += 1
        confirmed = kept + len(strengths) + sum(finding.quote is not None for finding in findings)
        lost = dropped + removed
        db.set_step(
            analysis_id, "verify", "done", f"{_plural(confirmed, 'quote')} confirmed" + (f", {lost} dropped" if lost else "")
        )
        return {
            "overview": overview, "quotes": {"kept": kept, "dropped": dropped}, "findings": findings,
            "strengths": strengths, "removed_quotes": removed,
        }

    def look_again(state: State) -> State:
        analysis_id = state["analysis_id"]
        db.set_step(analysis_id, "second_look", "running")
        findings, repeated = one_per_line(state["findings"])
        dropped, editor_name, outcome = 0, None, "done"
        try:
            findings, dropped, editor_name = second_look(
                findings, state["paper"], analysis_id, store, editor, provider_watcher(analysis_id, "second_look")
            )
            gone = dropped + repeated
            detail = f"{_plural(len(findings), 'issue')} kept" + (f", {gone} weak or repeated dropped" if gone else "")
            db.set_step(analysis_id, "second_look", "done", detail)
        except Exception as error:
            # The findings already have confirmed quotes, so they are shown with a warning instead of lost.
            if not isinstance(error, LLMUnavailable):
                log.exception("The second look failed on %s", analysis_id)
            outcome = "failed"
            reason = str(error) if isinstance(error, LLMUnavailable) else "Something went wrong in this step."
            db.set_step(analysis_id, "second_look", "failed", reason)
        checks = [*CHECKS, STRENGTHS] if fetch else CHECKS
        return {"report": _report(state, checks, findings, dropped + repeated, editor_name, outcome)}

    graph = StateGraph(State)
    graph.add_node("parse_pdf", parse)
    graph.add_node("index_passages", index)
    graph.add_node("write_overview", overview)
    graph.add_node("check_sections", checker("sections", lambda paper, show: check_sections(paper)))
    graph.add_node("check_references", checker("references", lambda paper, show: check_references(paper)))
    # The number check sends only a few lines, which suits the fast provider with the small limit.
    graph.add_node("check_numbers", checker("numbers", lambda paper, show: check_numbers(paper, editor, show)))
    graph.add_node("check_clarity", checker("clarity", lambda paper, show: check_clarity(paper, reviewer, show)))
    graph.add_node("check_claims", checker("claims", lambda paper, show: check_claims(paper, reviewer, show)))
    graph.add_node("check_methodology", checker("methodology", lambda paper, show: check_methodology(paper, reviewer, show)))
    graph.add_node("verify_quotes", verify)
    graph.add_node("take_second_look", look_again)

    side_by_side = ["index_passages", "write_overview", *(f"check_{key}" for key, _ in CHECKS)]
    if fetch:
        graph.add_node("fetch_pdf", get_pdf)
        graph.add_node("find_strengths", checker("strengths", lambda paper, show: find_strengths(paper, reviewer, show)))
        side_by_side.append("find_strengths")
        graph.add_edge(START, "fetch_pdf")
        graph.add_edge("fetch_pdf", "parse_pdf")
    else:
        graph.add_edge(START, "parse_pdf")
    for node in side_by_side:
        graph.add_edge("parse_pdf", node)
    graph.add_edge(side_by_side, "verify_quotes")
    graph.add_edge("verify_quotes", "take_second_look")
    graph.add_edge("take_second_look", END)
    return graph.compile()


def _tidy(text: str) -> str:
    """Models sometimes answer in fragments. Start with a capital and end with a full stop."""
    text = " ".join(text.split())
    if re.match(r"[a-z]+\s+[^=<>\s]", text):  # not "x = 2" or "iPhone"
        text = text[0].upper() + text[1:]
    return text if not text or text.rstrip("\"')\u201d\u2019")[-1:] in (".", "!", "?") else f"{text}."


def _issue(finding: Finding) -> dict:
    shown = finding.model_dump(exclude={"look_for", "certain"})
    return {**shown, "problem": _tidy(finding.problem), "fix": _tidy(finding.fix)}


def _report(
    state: State, checks: list[tuple[str, str]], findings: list[Finding], dropped: int, editor: str | None, second_look_outcome: str
) -> dict:
    provider = state["provider"]
    results, failed = state.get("checks", {}), state.get("failed_checks", {})
    # Most serious first, then in reading order, with absent things at the end of each group.
    ordered = sorted(findings, key=lambda finding: (SEVERITIES.index(finding.severity), finding.page or 10_000))
    strengths = without_conflicts(state["strengths"], findings)
    names = [name for result in results.values() for name in result.providers] + ([editor] if editor else [])
    return {
        "overview": state["overview"].model_dump(),
        "quotes": state["quotes"],
        "model": {"provider": provider.label, "name": provider.model, "shortened": state["shortened"]},
        "review": {
            "strengths": [{**strength.model_dump(exclude={"aspect"}), "why": _tidy(strength.why)} for strength in strengths],
            "issues": [_issue(finding) for finding in ordered],
            "checks": [
                {
                    "key": key,
                    "status": "failed" if key in failed else "done",
                    "note": failed.get(key) or results[key].note,
                    "found": len(strengths) if key == "strengths" else sum(finding.check == key for finding in findings),
                }
                for key, _ in checks
            ],
            "removed": {"quotes": state["removed_quotes"], "second_look": dropped},
            "second_look": second_look_outcome,
            "providers": list(dict.fromkeys(names)),
            "shortened": any(result.shortened for result in results.values()),
        },
    }
