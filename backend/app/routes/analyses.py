"""Start an analysis, follow its progress and read its report."""

import json
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile

from ..agent.graph import STEPS
from ..errors import ApiError
from ..limits import too_large
from ..papers.intake import PdfRejected, check_pdf
from ..session import current_session, ensure_session

router = APIRouter()
CHUNK = 1024 * 1024


def _display_name(filename: str | None) -> str:
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(char for char in name if char.isprintable()).strip()
    return name[:200] or "paper.pdf"


def _save(file: UploadFile, path: Path, max_mb: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    with path.open("wb") as target:
        while chunk := file.file.read(CHUNK):
            size += len(chunk)
            if size > max_mb * 1024 * 1024:
                raise too_large(max_mb)
            target.write(chunk)
    if size == 0:
        raise ApiError(400, "empty", "This file is empty. Choose another PDF.")


@router.post("/analyze", status_code=202)
def analyze(request: Request, file: UploadFile | None = File(None), session: str = Depends(ensure_session)):
    state = request.app.state
    if file is None:
        raise ApiError(400, "no_file", "Choose a PDF to analyse.")
    if not state.llm.providers:
        raise ApiError(
            503, "no_model", "No language model is set up yet. Add an API key to .env, then restart the backend."
        )
    analysis_id = secrets.token_urlsafe(16)
    # The stored name comes from us, never from the upload.
    path = state.settings.upload_path / f"{analysis_id}.pdf"
    try:
        _save(file, path, state.settings.max_upload_mb)
        page_count = check_pdf(path, state.settings.max_pages)
        filename = _display_name(file.filename)
        state.db.create_analysis(
            analysis_id, session=session, source="upload", filename=filename, page_count=page_count, steps=STEPS
        )
    except PdfRejected as error:
        path.unlink(missing_ok=True)
        raise ApiError(422, error.code, error.message) from error
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    state.runner.start(analysis_id, path, filename)
    return {"id": analysis_id}


def owned_analysis(request: Request, analysis_id: str, session: str) -> dict:
    # The same answer for "doesn't exist" and "not yours", so ids can't be probed.
    analysis = request.app.state.db.get_analysis(analysis_id, session) if session else None
    if not analysis:
        raise ApiError(
            404, "not_found",
            "This report isn't available in this browser. Uploads can only be opened where they were added.",
        )
    return analysis


@router.get("/status/{analysis_id}")
def status(request: Request, analysis_id: str, session: str = Depends(current_session)):
    analysis = owned_analysis(request, analysis_id, session)
    return {
        "id": analysis_id,
        "status": analysis["status"],
        "error": analysis["error"],
        "filename": analysis["filename"],
        "title": analysis["title"],
        "page_count": analysis["page_count"],
        "steps": request.app.state.db.get_steps(analysis_id),
    }


@router.get("/report/{analysis_id}")
def report(request: Request, analysis_id: str, session: str = Depends(current_session)):
    analysis = owned_analysis(request, analysis_id, session)
    if analysis["status"] != "done":
        raise ApiError(409, "not_ready", "This report isn't ready yet.")
    return {
        "id": analysis_id,
        "source": analysis["source"],
        "filename": analysis["filename"],
        "title": analysis["title"],
        "page_count": analysis["page_count"],
        **json.loads(analysis["report_json"]),
    }
