"""The analysis pipeline as a LangGraph graph: parse, then index and overview together, then verify."""

import logging
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from ..db import Database
from ..llm.client import LLMClient
from ..llm.providers import Provider
from ..papers.parser import ParsedPaper, parse_pdf
from ..retrieval.store import PassageStore
from .overview import Overview, check_quotes, write_overview

log = logging.getLogger(__name__)

STEPS = [
    ("parse", "Reading the pages"),
    ("index", "Making the paper searchable"),
    ("overview", "Writing the overview"),
    ("verify", "Checking every quote against its page"),
]


class State(TypedDict, total=False):
    analysis_id: str
    pdf_path: Path
    filename: str
    paper: ParsedPaper
    overview: Overview
    provider: Provider
    shortened: bool
    report: dict


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def build_graph(db: Database, llm: LLMClient, store: PassageStore):
    def parse(state: State) -> State:
        analysis_id = state["analysis_id"]
        db.set_step(analysis_id, "parse", "running")
        paper = parse_pdf(state["pdf_path"], fallback_title=Path(state["filename"]).stem)
        db.save_paper(analysis_id, paper.title, paper.model_dump_json())
        detail = f"{_plural(len(paper.pages), 'page')}, {_plural(len(paper.sections), 'section')}"
        db.set_step(analysis_id, "parse", "done", detail)
        return {"paper": paper}

    def index(state: State) -> State:
        analysis_id = state["analysis_id"]
        db.set_step(analysis_id, "index", "running")
        try:
            passages = store.ensure(analysis_id, state["paper"])
            db.set_step(analysis_id, "index", "done", _plural(len(passages), "passage"))
        except Exception:
            # The overview doesn't need the index, and the chat builds it again when it's missing.
            log.exception("Indexing %s failed", analysis_id)
            db.set_step(analysis_id, "index", "failed", "Will try again when you open the chat")
        return {}

    def overview(state: State) -> State:
        analysis_id = state["analysis_id"]

        def show_provider(provider: Provider, problem: str | None) -> None:
            detail = f"Using {provider.label}" if not problem else f"{problem}. Trying {provider.label}"
            db.set_step(analysis_id, "overview", "running", detail)

        result, provider, shortened = write_overview(state["paper"], llm, show_provider)
        db.set_step(analysis_id, "overview", "done", f"Written by {provider.label}")
        return {"overview": result, "provider": provider, "shortened": shortened}

    def verify(state: State) -> State:
        analysis_id = state["analysis_id"]
        db.set_step(analysis_id, "verify", "running")
        checked, kept, dropped = check_quotes(state["overview"], state["paper"])
        detail = f"{_plural(kept, 'quote')} confirmed" + (f", {dropped} dropped" if dropped else "")
        db.set_step(analysis_id, "verify", "done", detail)
        provider = state["provider"]
        return {
            "report": {
                "overview": checked.model_dump(),
                "quotes": {"kept": kept, "dropped": dropped},
                "model": {"provider": provider.label, "name": provider.model, "shortened": state["shortened"]},
            }
        }

    graph = StateGraph(State)
    graph.add_node("parse_pdf", parse)
    graph.add_node("index_passages", index)
    graph.add_node("write_overview", overview)
    graph.add_node("verify_quotes", verify)
    graph.add_edge(START, "parse_pdf")
    graph.add_edge("parse_pdf", "index_passages")
    graph.add_edge("parse_pdf", "write_overview")
    graph.add_edge(["index_passages", "write_overview"], "verify_quotes")
    graph.add_edge("verify_quotes", END)
    return graph.compile()
