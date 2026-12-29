"""Takes a second look at each finding, so wrong or petty ones never reach the reader.

A model that didn't write the finding sees the quoted line, the text around it and the
passages that would prove it wrong, then decides whether it holds.
"""

import logging
import re
from typing import Literal

from pydantic import BaseModel, Field

from ..llm.client import LLMClient
from ..llm.prompting import wrap_paper
from ..papers.parser import ParsedPaper
from ..retrieval.passages import Passage, split_paper
from ..retrieval.store import PassageStore
from .checks import SEVERITIES, Finding, Severity
from .checks.judgement import OnProvider
from .evidence import Evidence, confirm_quotes
from .reading import CHARS_PER_TOKEN, PROMPT_TOKENS

log = logging.getLogger(__name__)
RELATED = 3
AROUND = 700
# An admitted limit says what wasn't done, isn't known or doesn't hold.
LIMITING = re.compile(
    r"\b(?:not|no|none|never|only|cannot|unknown|unclear|unable|may|might|limit\w*|restrict\w*|lack\w*|without|small|few|"
    r"needs?|requires?|depends?|assum\w+|fails?|future|remains?)\b|n't\b", re.IGNORECASE,
)
PROMISES = re.compile(r"abstract|introduction|front matter|conclusion", re.IGNORECASE)


class Ruling(BaseModel):
    id: int
    reason: str
    verdict: Literal["holds", "paper_covers_it", "misread", "not_applicable", "petty", "duplicate"]
    proof_page: int
    proof_quote: str
    same_as: str
    severity: Severity


class Rulings(BaseModel):
    rulings: list[Ruling] = Field(json_schema_extra={"minItems": 1})


SYSTEM = """You are the senior editor of a research journal. A reviewer has written findings about a paper. Decide which ones the author should see.

For each finding you get its text, the quoted line with the text around it, and related passages from other parts of the paper. Findings about something absent have no quote; their passages are the places most likely to prove them wrong.

Give one ruling for every finding:
- reason: first check the finding against the text shown, in one sentence.
- verdict:
  - holds: the finding is right and useful. Use this when none of the others clearly fits.
  - paper_covers_it: the paper does what the finding says is missing, or gives the evidence it asks for. You must prove it: copy the exact line that does so into proof_quote, 8 to 40 words, and its page into proof_page. A plan or promise to do something isn't proof. For a missing section, the line has to do that section's job. A limitation, for example, is a line where the authors say what their own study didn't test, can't show or can't handle. A result or its explanation isn't one.
  - misread: the quoted line doesn't show the problem.
  - not_applicable: this kind of paper doesn't need it.
  - petty: a matter of taste, a complaint about broken PDF text, or a demand to prove something the authors simply describe, such as their setup, data or focus. A contradiction, or an unexplained abbreviation that readers outside the topic won't know, isn't petty.
  - duplicate: another finding makes the same point. Put its number in same_as, such as "2" or "A1". Judge the more specific one on its own merits.
- proof_page, proof_quote and same_as: use 0, "" and "" when they don't apply.
- severity: high if it could change the conclusions or badly mislead readers, medium if it weakens the paper, low if it is a small improvement. Lower the reviewer's rating when it is too high.

{data_rule}"""


def _squash(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).lower()


def _around(finding: Finding, paper: ParsedPaper) -> str:
    """The quoted line with some text on either side."""
    page = next((page.text for page in paper.pages if page.number == finding.page), "")
    words = [re.escape(word) for word in (finding.quote or "").split()[:6]]
    match = re.search(r"[\s-]*".join(words), page, re.IGNORECASE) if words else None
    start = max(0, match.start() - AROUND // 2) if match else 0
    return " ".join(page[start:start + AROUND + len(finding.quote or "")].split())


def _related(finding: Finding, analysis_id: str, store: PassageStore, passages: list[Passage]) -> list[Passage]:
    query = finding.look_for or f"{finding.quote} {finding.problem}"
    try:
        numbers = store.search(analysis_id, query, RELATED + 2)
    except Exception:
        log.exception("Searching for the second look failed")
        return []
    quote = _squash(finding.quote or "")[:60]
    found = [passages[number] for number in numbers if number < len(passages)]
    return [passage for passage in found if not quote or quote not in _squash(passage.text)][:RELATED]


def second_look(
    findings: list[Finding], paper: ParsedPaper, analysis_id: str, store: PassageStore, llm: LLMClient, on_provider: OnProvider,
) -> tuple[list[Finding], int, str | None]:
    """Return (findings that hold, how many were dropped, who decided)."""
    open_questions = [finding for finding in findings if not finding.certain]
    if not open_questions:
        return findings, 0, None
    passages = split_paper(paper)
    related = [_related(finding, analysis_id, store, passages) for finding in open_questions]
    certain = [finding for finding in findings if finding.certain]
    accepted = "\n".join(f"A{number}. {finding.type}: {finding.problem}" for number, finding in enumerate(certain, 1))[:1500]
    headings = ", ".join(section.title for section in paper.sections if section.title != "Front matter")

    def build_prompt(max_input_tokens: int) -> tuple[str, str]:
        room = int((max_input_tokens - PROMPT_TOKENS) * CHARS_PER_TOKEN) - len(headings[:1500]) - len(accepted)
        share = max(400, room // len(open_questions))
        blocks = []
        for number, (finding, others) in enumerate(zip(open_questions, related, strict=True), 1):
            block = [
                f"### Finding {number} ({finding.check}, {finding.severity}): {finding.type}",
                finding.problem,
                f'Quoted line (page {finding.page}): "{finding.quote}"' if finding.quote else "Quoted line: none, because it is said to be absent.",
            ]
            if finding.quote:
                block.append(f"Around it: {_around(finding, paper)}")
            block += [f"Elsewhere (page {passage.page}, {passage.section}): {' '.join(passage.text.split())}" for passage in others]
            blocks.append("\n".join(block)[:share])
        intro = f"Section headings: {headings[:1500]}\n\n" + (f"Already accepted:\n{accepted}\n\n" if accepted else "")
        rule, wrapped = wrap_paper(intro + "\n\n".join(blocks))
        return SYSTEM.format(data_rule=rule), f"{wrapped}\n\nRule on all {len(open_questions)} findings."

    answer, provider = llm.ask(Rulings, build_prompt, on_provider)
    rulings = {ruling.id: ruling for ruling in answer.rulings}
    accepted_names = {f"A{number}" for number in range(1, len(findings) - len(open_questions) + 1)}
    kept, dropped, number = [], 0, 0
    for finding in findings:
        if finding.certain:
            kept.append(finding)
            continue
        number += 1
        ruling = rulings.get(number)
        if ruling and _should_drop(ruling, finding, rulings, accepted_names, paper):
            log.debug("Dropped %s (%s): %s", finding.type, ruling.verdict, ruling.reason)
            dropped += 1
            continue
        # It may only lower a rating. Raising it made small remarks look serious.
        lower = max(finding.severity, ruling.severity, key=SEVERITIES.index) if ruling else finding.severity
        if finding.type == "Contradiction" and lower == "low":
            lower = "medium"  # one of the two statements is wrong, which is never a small thing
        kept.append(finding.model_copy(update={"severity": lower}))
    return kept, dropped, provider.label


def one_per_line(findings: list[Finding]) -> tuple[list[Finding], int]:
    """Keep the first finding on each quoted line, because several checks often notice the same mistake.

    References are left out: a wrong citation says nothing else about its sentence.
    """
    kept: list[Finding] = []
    lines: list[str] = []
    for finding in findings:
        if finding.quote and finding.check != "references":
            line = _squash(finding.quote)
            if any(line in other or other in line for other in lines):
                continue
            lines.append(line)
        kept.append(finding)
    return kept, len(findings) - len(kept)


def _should_drop(
    ruling: Ruling, finding: Finding, rulings: dict[int, Ruling], accepted: set[str], paper: ParsedPaper
) -> bool:
    """The second look has to back up its decisions too, so a real problem can't be waved away."""
    if ruling.verdict == "holds":
        return False
    if ruling.verdict == "paper_covers_it":
        return _is_proof(ruling, finding, paper)
    if ruling.verdict == "duplicate":
        other = ruling.same_as.strip().strip("#[]").upper().removeprefix("FINDING").strip()
        if other in accepted:
            return True
        # Only drop it for a twin that stays, or both would disappear.
        twin = rulings.get(int(other)) if other.isdigit() and int(other) != ruling.id else None
        return bool(twin) and twin.verdict == "holds"
    # Something absent can only be ruled out by showing where it is.
    return finding.quote is not None


def _is_proof(ruling: Ruling, finding: Finding, paper: ParsedPaper) -> bool:
    pages = {page.number: page.text for page in paper.pages}
    if finding.check == "methodology" and finding.quote is None:
        # "We study which parts matter" in the introduction only promises it.
        pages = {}
        for section in paper.sections:
            if not PROMISES.search(section.title):
                for part in section.parts:
                    pages[part.number] = f"{pages.get(part.number, '')}\n{part.text}"
    if "limitations" in finding.type and not LIMITING.search(ruling.proof_quote):
        return False
    proof, _ = confirm_quotes([Evidence(page=ruling.proof_page, quote=ruling.proof_quote)], pages)
    return bool(proof) and _squash(proof[0].quote) != _squash(finding.quote or "")
