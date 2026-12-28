"""Runs analyses in the background, one thread per paper."""

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..db import Database
from ..llm.client import LLMClient, LLMUnavailable
from ..retrieval.store import PassageStore
from .graph import build_graph

log = logging.getLogger(__name__)
WORKERS = 2


class Runner:
    def __init__(self, db: Database, llm: LLMClient, store: PassageStore, reviewer: LLMClient, editor: LLMClient):
        self._db = db
        self._graph = build_graph(db, llm, store, reviewer, editor)
        self._pool = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="analysis")

    def start(self, analysis_id: str, pdf_path: Path, filename: str) -> None:
        self._pool.submit(self._run, analysis_id, pdf_path, filename)

    def _run(self, analysis_id: str, pdf_path: Path, filename: str) -> None:
        try:
            self._db.set_running(analysis_id)
            result = self._graph.invoke({"analysis_id": analysis_id, "pdf_path": pdf_path, "filename": filename})
            self._db.finish(analysis_id, result["report"])
        except LLMUnavailable as error:
            self._db.fail(analysis_id, f"The analysis couldn't finish. {error}")
        except Exception:
            log.exception("Analysis %s failed", analysis_id)
            self._db.fail(analysis_id, "Something went wrong while analysing this paper. Try uploading it again.")
        finally:
            # Only the extracted text is kept; the PDF itself is no longer needed.
            pdf_path.unlink(missing_ok=True)

    def stop(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
