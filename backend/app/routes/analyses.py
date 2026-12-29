"""Search arXiv, start an analysis, follow its progress, read its report and keep a list of papers."""

import json
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

from ..agent.graph import ARXIV_STEPS, STEPS
from ..db import AlreadyAnalysed
from ..errors import ApiError
from ..limits import too_large
from ..papers.arxiv import MAX_START, PAGE_SIZE, ArxivError, ArxivPaper, find_id
from ..papers.intake import PdfRejected, check_pdf
from ..session import current_user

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
    user: dict = Depends(current_user),
):
    if not request.app.state.llm.providers:
        raise ApiError(
            503, "no_model", "No language model is set up yet. Add an API key to .env, then restart the backend."
        )
    if file is not None and arxiv_id:
        raise ApiError(400, "two_papers", "Send either a PDF or an arXiv ID, not both.")
    if arxiv_id:
        return {"id": _analyze_arxiv(request.app.state, arxiv_id, user["id"])}
    if file is None:
        raise ApiError(400, "no_file", "Choose a PDF to analyse.")
    return {"id": _analyze_upload(request.app.state, file, user["id"])}


def _spend_paper(state, user_id: str) -> None:
    limit = state.settings.daily_papers
    if not state.accounts.spend(user_id, "papers", limit):
        raise ApiError(429, "daily_limit", f"You've used today's {limit} new papers. More are possible after midnight UTC.")


def _analyze_arxiv(state, text: str, user_id: str) -> str:
    """Start an analysis of an arXiv paper, or return the one this version already has. Either way it's on the person's list."""
    analysis_id = _find_or_start(state, text, user_id)
    state.db.add_to_library(user_id, analysis_id)
    return analysis_id


def _find_or_start(state, text: str, user_id: str) -> str:
    # Only the checked id is taken from a pasted link. Addresses are always built from that id.
    wanted = find_id(text)
    if not wanted:
        raise ApiError(422, "bad_arxiv_id", "This isn't an arXiv link or ID. It should look like https://arxiv.org/abs/1706.03762 or 1706.03762.")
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
        _spend_paper(state, user_id)
        try:
            state.db.create_analysis(
                analysis_id, owner="", source="arxiv", filename=filename, page_count=0, steps=ARXIV_STEPS,
                title=paper.title, arxiv=(paper.full_id, json.dumps(_details(paper))),
            )
        except AlreadyAnalysed:
            state.accounts.refund(user_id, "papers")
            continue
        state.runner.start(analysis_id, state.settings.upload_path / f"{analysis_id}.pdf", filename, paper)
        return analysis_id
    raise ApiError(503, "busy", "Someone else just started this paper. Try again in a moment.")


def _analyze_upload(state, file: UploadFile, user_id: str) -> str:
    analysis_id = secrets.token_urlsafe(16)
    # The stored name comes from us, never from the upload.
    path = state.settings.upload_path / f"{analysis_id}.pdf"
    try:
        _save(file, path, state.settings.max_upload_mb)
        page_count = check_pdf(path, state.settings.max_pages)
        filename = _display_name(file.filename)
        _spend_paper(state, user_id)
        state.db.create_analysis(
            analysis_id, owner=user_id, source="upload", filename=filename, page_count=page_count, steps=STEPS
        )
        state.db.add_to_library(user_id, analysis_id)
    except PdfRejected as error:
        path.unlink(missing_ok=True)
        raise ApiError(422, error.code, error.message) from error
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    state.runner.start(analysis_id, path, filename)
    return analysis_id


def readable_analysis(request: Request, analysis_id: str, user: dict) -> dict:
    # The same answer for "doesn't exist" and "not yours", so ids can't be probed.
    analysis = request.app.state.db.get_analysis(analysis_id, user["id"])
    if not analysis:
        raise ApiError(
            404, "not_found",
            "This report isn't in your account. An uploaded paper can only be opened by the person who added it.",
        )
    return analysis


@router.get("/papers")
def papers(request: Request, user: dict = Depends(current_user)):
    """The person's own list, newest first, and what they have left today. A limit of 0 is no limit."""
    state = request.app.state
    return {
        "papers": state.db.library(user["id"]),
        "today": {"used": state.accounts.used(user["id"], "papers"), "limit": state.settings.daily_papers},
    }


@router.delete("/papers/{analysis_id}", status_code=204)
def remove_paper(request: Request, analysis_id: str, user: dict = Depends(current_user)):
    state = request.app.state
    analysis = readable_analysis(request, analysis_id, user)
    if analysis["owner"] == user["id"] and analysis["status"] in ("queued", "running"):
        raise ApiError(409, "still_running", "This paper is still being analysed. Delete it when that's done.")
    if state.db.remove(user["id"], analysis_id):
        state.store.forget(analysis_id)


@router.get("/status/{analysis_id}")
def status(request: Request, analysis_id: str, user: dict = Depends(current_user)):
    analysis = readable_analysis(request, analysis_id, user)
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
def report(request: Request, analysis_id: str, user: dict = Depends(current_user)):
    analysis = readable_analysis(request, analysis_id, user)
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
