"""Ask questions about a finished report."""

import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ..agent.chat import EARLIER_EXCHANGES, Exchange
from ..errors import ApiError
from ..llm.client import LLMUnavailable
from ..papers.parser import ParsedPaper
from ..session import current_user
from .analyses import readable_analysis

log = logging.getLogger(__name__)
router = APIRouter()
MAX_QUESTION = 1000


class Question(BaseModel):
    question: str


@router.get("/chat/{analysis_id}")
def history(request: Request, analysis_id: str, user: dict = Depends(current_user)):
    readable_analysis(request, analysis_id, user)
    return {"messages": request.app.state.db.get_chats(analysis_id, user["id"])}


@router.post("/chat/{analysis_id}")
def ask(request: Request, analysis_id: str, body: Question, user: dict = Depends(current_user)):
    state = request.app.state
    analysis = readable_analysis(request, analysis_id, user)
    question = " ".join(body.question.split())
    if not question:
        raise ApiError(422, "empty_question", "Type a question first.")
    if len(question) > MAX_QUESTION:
        raise ApiError(422, "long_question", f"Keep the question under {MAX_QUESTION} characters.")
    if analysis["status"] != "done":
        raise ApiError(409, "not_ready", "You can ask questions once the report is ready.")

    limit = state.settings.daily_questions
    if not state.accounts.spend(user["id"], "questions", limit):
        raise ApiError(429, "daily_limit", f"You've used today's {limit} questions. More are possible after midnight UTC.")
    earlier = [
        Exchange(question=chat["question"], answer=" ".join(part["text"] for part in chat["answer"]["statements"]))
        for chat in state.db.get_chats(analysis_id, user["id"])[-EARLIER_EXCHANGES:]
        if chat["answer"]["statements"]
    ]
    try:
        result = state.chat.invoke({
            "analysis_id": analysis_id,
            "paper": ParsedPaper.model_validate_json(analysis["paper_json"]),
            "question": question,
            "history": earlier,
        })
    except LLMUnavailable as error:
        state.accounts.refund(user["id"], "questions")
        raise ApiError(503, "no_answer", f"No answer this time. {error} Try again in a minute.") from error
    except Exception as error:
        log.exception("Chat about %s failed", analysis_id)
        raise ApiError(500, "chat_failed", "Something went wrong while answering. Try again.") from error
    answer = result["answer"].model_dump()
    if analysis["source"] == "arxiv":  # opened from a shared link, so it may not be on their list yet
        state.db.add_to_library(user["id"], analysis_id)
    return {"id": state.db.add_chat(analysis_id, user["id"], question, answer), "question": question, "answer": answer}
