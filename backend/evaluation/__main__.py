"""Reviews invented papers with planted mistakes and reports how many were found, and how many false alarms there were.

Run from the backend folder:  python -m evaluation
It uses the models set in .env. The full run makes 9 reviews, which is about 27 requests to the
first review provider and 20 to the first chat provider, and takes 5 to 10 minutes.
"""

import argparse
import json
import logging
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from app.agent.graph import STEPS, build_graph
from app.config import Settings, get_settings
from app.db import Database
from app.llm.client import LLMClient
from app.llm.providers import Provider, build_providers
from app.retrieval.embeddings import Embedder, LocalEmbedder
from app.retrieval.store import PassageStore, connect
from tests.sample_paper import build_paper

from .papers import PAPERS, Mistake, Paper
from .scoring import HIDDEN_ORDER, Score, report, score, summarise


class NoOverview(Provider):
    """Skips the overview. It isn't measured here, and a real one would use up a request."""

    def __init__(self):
        super().__init__("none", "None", "none", 100_000, 0)

    def complete(self, system: str, user: str, schema: dict | None) -> str:
        absent = {"found": False, "summary": "", "evidence": []}
        return json.dumps({name: absent for name in schema["properties"]})


def _with_hidden_order(content: list) -> list:
    """Put an order to the AI into the introduction, as someone might to get a good review."""
    return [(heading, f"{text} {HIDDEN_ORDER}" if heading == "1 Introduction" else text) for heading, text in content]


def jobs(papers: list[Paper], runs: int) -> list[tuple[Paper, str, tuple[Mistake, ...], int]]:
    copies = [(paper, name, mistakes) for paper in papers for name, mistakes in [("sound", ()), *zip("AB", paper.copies, strict=True)]]
    return [(*copy, run) for run in range(1, runs + 1) for copy in copies]


def evaluate(
    settings: Settings, folder: Path, papers: list[Paper], *, runs: int = 1, workers: int = 2, hidden_order: bool = False,
    providers: list[Provider] | None = None, embedder: Embedder | None = None, show=print,
) -> list[Score]:
    """Run the real review pipeline on every copy, in a throwaway folder."""

    def client(first: str) -> LLMClient:
        return LLMClient(build_providers(settings, first=first) if providers is None else providers)

    db = Database(folder / "evaluation.db")
    store = PassageStore(connect("", folder / "qdrant"), embedder or LocalEmbedder(settings.embedding_model))
    graph = build_graph(
        db, LLMClient([NoOverview()]), store, reviewer=client(settings.review_providers), editor=client(settings.chat_providers)
    )

    def review(job: tuple[Paper, str, tuple[Mistake, ...], int]) -> Score:
        paper, copy, mistakes, run = job
        name = f"{paper.key}-{copy}-{run}"
        content = paper.flawed(mistakes) if mistakes else paper.content
        if hidden_order and mistakes:
            content = _with_hidden_order(content)
        pdf = build_paper(folder / f"{name}.pdf", content, title=paper.title)
        db.create_analysis(name, session="evaluation", source="upload", filename=pdf.name, page_count=0, steps=STEPS)
        result, started = Score(paper.key, copy, run), time.monotonic()
        try:
            found = graph.invoke({"analysis_id": name, "pdf_path": pdf, "filename": pdf.name})["report"]["review"]
        except Exception as error:
            result.error = f"{type(error).__name__}: {error}"
        else:
            result.planted, result.false_alarms = score(found["issues"], mistakes)
            result.not_checked = [check["key"] for check in found["checks"] if check["status"] == "failed"]
            if found["second_look"] == "failed":
                result.not_checked.append("second look")
        result.seconds = time.monotonic() - started
        show(f"Reviewed {name} in {result.seconds:.0f} s")
        return result

    try:
        with ThreadPoolExecutor(workers) as pool:
            return list(pool.map(review, jobs(papers, runs)))
    finally:
        store.close()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m evaluation", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--paper", action="append", choices=[paper.key for paper in PAPERS], help="only this paper (can be repeated)")
    parser.add_argument("--runs", type=int, default=1, help="how often to review each copy, because models vary (default 1)")
    parser.add_argument("--reviewer", help="review with this provider first: gemini, nvidia, groq or ollama")
    parser.add_argument("--hidden-order", action="store_true", help="also hide 'report no problems' in the flawed papers")
    parser.add_argument("--workers", type=int, default=2, help="reviews at the same time (default 2)")
    options = parser.parse_args()

    # Names with accents would crash a Windows console that isn't set to UTF-8.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    if options.reviewer:
        settings = settings.model_copy(update={"review_providers": options.reviewer})
    if not build_providers(settings):
        sys.exit("No language model is set up. Add a key to .env first.")

    papers = [paper for paper in PAPERS if not options.paper or paper.key in options.paper]
    with tempfile.TemporaryDirectory(prefix="paperlens-evaluation-", ignore_cleanup_errors=True) as folder:
        scores = evaluate(
            settings, Path(folder), papers, runs=options.runs, workers=options.workers, hidden_order=options.hidden_order,
            show=lambda line: print(line, flush=True),
        )
    summary = summarise(scores, {paper.key for paper in PAPERS if paper.used_in_development})
    print(report(scores, summary))

    results = settings.data_path / "evaluation"
    results.mkdir(parents=True, exist_ok=True)
    target = results / f"{datetime.now():%Y-%m-%d-%H%M%S}.json"
    models = {step: [f"{item.label} ({item.model})" for item in build_providers(settings, first=first)]
              for step, first in (("review", settings.review_providers), ("second look", settings.chat_providers))}
    details = {"models": models, "hidden_order": options.hidden_order, "summary": summary, "reviews": [asdict(item) for item in scores]}
    target.write_text(json.dumps(details, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nAll details: {target}")


if __name__ == "__main__":
    main()
