"""Search arXiv, start an analysis, follow its progress and read its report."""

import json
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

from ..agent.graph import ARXIV_STEPS, STEPS
from ..db import AlreadyAnalysed
from ..errors import ApiError
from ..limits import too_large
from ..papers.arxiv import MAX_START, PAGE_SIZE, ArxivError, ArxivPaper, parse_id
from ..papers.intake import PdfRejected, check_pdf
from ..session import current_session, ensure_session

router = APIRouter()
CHUNK = 1024 * 1024
MAX_QUERY = 300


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


def _details(paper: ArxivPaper) -> dict:
    return {**paper.model_dump(exclude={"abstract"}), "page_url": paper.page_url, "pdf_url": paper.pdf_url}


@router.get("/search")
def search(request: Request, q: str = "", start: int = 0):
    query = " ".join(q.split())
    if not query:
        raise ApiError(422, "empty_query", "Type something to search for.")
    if len(query) > MAX_QUERY:
        raise ApiError(422, "long_query", f"Keep the search under {MAX_QUERY} characters.")
    if start < 0 or start > MAX_START or start % PAGE_SIZE:
        raise ApiError(422, "bad_start", "There are no more results to show. Try a more specific search.")
    try:
        found = request.app.state.arxiv.search(query, start)
    except ArxivError as error:
        raise ApiError(503, "arxiv", str(error)) from error
    following = start + PAGE_SIZE
    return {
        "query": query,
        "total": found.total,
        "next": following if found.papers and following < min(found.total, MAX_START + 1) else None,
        "results": [{**_details(paper), "abstract": paper.abstract} for paper in found.papers],
    }


@router.post("/analyze", status_code=202)
def analyze(
    request: Request, file: UploadFile | None = File(None), arxiv_id: str | None = Form(None),
    session: str = Depends(ensure_session),
):
    if not request.app.state.llm.providers:
        raise ApiError(
            503, "no_model", "No language model is set up yet. Add an API key to .env, then restart the backend."
        )
    if file is not None and arxiv_id:
        raise ApiError(400, "two_papers", "Send either a PDF or an arXiv ID, not both.")
    if arxiv_id:
        return {"id": _analyze_arxiv(request.app.state, arxiv_id)}
    if file is None:
        raise ApiError(400, "no_file", "Choose a PDF to analyse.")
    return {"id": _analyze_upload(request.app.state, file, session)}


def _analyze_arxiv(state, text: str) -> str:
    """Start an analysis of an arXiv paper, or return the one this version already has."""
    wanted = parse_id(text.strip())
    if not wanted:
        raise ApiError(422, "bad_arxiv_id", "This isn't an arXiv ID. It should look like 1706.03762 or 1706.03762v7.")
    arxiv_id, version = wanted
    if version and (known := state.db.find_arxiv(f"{arxiv_id}v{version}")):
        return known
    try:
        paper = state.arxiv.lookup(arxiv_id, version)
    except ArxivError as error:
        raise ApiError(503, "arxiv", str(error)) from error
    if not paper:
        raise ApiError(404, "no_paper", "arXiv has no paper with this ID.")
    analysis_id = secrets.token_urlsafe(16)
    filename = f"arXiv:{paper.full_id}"
    for _ in range(2):
        if known := state.db.find_arxiv(paper.full_id):
            return known
        try:
            state.db.create_analysis(
                analysis_id, session="", source="arxiv", filename=filename, page_count=0, steps=ARXIV_STEPS,
                title=paper.title, arxiv=(paper.full_id, json.dumps(_details(paper))),
            )
        except AlreadyAnalysed:
            continue
        state.runner.start(analysis_id, state.settings.upload_path / f"{analysis_id}.pdf", filename, paper)
        return analysis_id
    raise ApiError(503, "busy", "Someone else just started this paper. Try again in a moment.")


def _analyze_upload(state, file: UploadFile, session: str) -> str:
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
    return analysis_id


def readable_analysis(request: Request, analysis_id: str, session: str) -> dict:
    # The same answer for "doesn't exist" and "not yours", so ids can't be probed.
    analysis = request.app.state.db.get_analysis(analysis_id, session)
    if not analysis:
        raise ApiError(
            404, "not_found",
            "This report isn't available in this browser. Uploads can only be opened where they were added.",
        )
    return analysis


@router.get("/status/{analysis_id}")
def status(request: Request, analysis_id: str, session: str = Depends(current_session)):
    analysis = readable_analysis(request, analysis_id, session)
    return {
        "id": analysis_id,
        "source": analysis["source"],
        "arxiv": json.loads(analysis["arxiv_json"]) if analysis["arxiv_json"] else None,
        "status": analysis["status"],
        "error": analysis["error"],
        "filename": analysis["filename"],
        "title": analysis["title"],
        "page_count": analysis["page_count"],
        "steps": request.app.state.db.get_steps(analysis_id),
    }


@router.get("/report/{analysis_id}")
def report(request: Request, analysis_id: str, session: str = Depends(current_session)):
    analysis = readable_analysis(request, analysis_id, session)
    if analysis["status"] != "done":
        raise ApiError(409, "not_ready", "This report isn't ready yet.")
    return {
        "id": analysis_id,
        "source": analysis["source"],
        "arxiv": json.loads(analysis["arxiv_json"]) if analysis["arxiv_json"] else None,
        "filename": analysis["filename"],
        "title": analysis["title"],
        "page_count": analysis["page_count"],
        **json.loads(analysis["report_json"]),
    }
