"""Runs analyses in the background, one thread per paper."""

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..db import Database
from ..llm.client import LLMClient, LLMUnavailable
from ..papers.arxiv import ArxivError, ArxivPaper
from ..papers.intake import PdfRejected
from ..retrieval.store import PassageStore
from .graph import Fetch, build_graph

log = logging.getLogger(__name__)
WORKERS = 2


def _is_complete(report: dict) -> bool:
    """A report with a failed check is shown, but not handed to the next person who asks for the paper."""
    review = report["review"]
    return review["second_look"] == "done" and all(check["status"] == "done" for check in review["checks"])


class Runner:
    def __init__(
        self, db: Database, llm: LLMClient, store: PassageStore, reviewer: LLMClient, editor: LLMClient, fetch: Fetch
    ):
        self._db = db
        self._store = store
        self._uploads = build_graph(db, llm, store, reviewer, editor)
        self._arxiv = build_graph(db, llm, store, reviewer, editor, fetch)
        self._pool = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="analysis")

    def start(self, analysis_id: str, pdf_path: Path, filename: str, arxiv: ArxivPaper | None = None) -> None:
        self._pool.submit(self._run, analysis_id, pdf_path, filename, arxiv)

    def _run(self, analysis_id: str, pdf_path: Path, filename: str, arxiv: ArxivPaper | None) -> None:
        state = {"analysis_id": analysis_id, "pdf_path": pdf_path, "filename": filename}
        try:
            self._db.set_running(analysis_id)
            result = self._arxiv.invoke({**state, "arxiv": arxiv}) if arxiv else self._uploads.invoke(state)
            self._db.finish(analysis_id, result["report"], reusable=_is_complete(result["report"]))
        except LLMUnavailable as error:
            self._db.fail(analysis_id, f"The analysis couldn't finish. {error}")
        except (ArxivError, PdfRejected) as error:
            self._db.fail(analysis_id, str(error))
        except Exception:
            log.exception("Analysis %s failed", analysis_id)
            self._db.fail(analysis_id, "Something went wrong while analysing this paper. Try again.")
        finally:
            # Only the extracted text is kept; the PDF itself is no longer needed.
            pdf_path.unlink(missing_ok=True)
            if not self._db.exists(analysis_id):  # its owner deleted their account in the meantime
                self._store.forget(analysis_id)

    def stop(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
