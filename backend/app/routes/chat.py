"""Ask questions about a finished report."""

import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ..agent.chat import EARLIER_EXCHANGES, Exchange
from ..errors import ApiError
from ..llm.client import LLMUnavailable
from ..papers.parser import ParsedPaper
from ..session import current_session, ensure_session
from .analyses import readable_analysis

log = logging.getLogger(__name__)
router = APIRouter()
MAX_QUESTION = 1000


class Question(BaseModel):
    question: str


@router.get("/chat/{analysis_id}")
def history(request: Request, analysis_id: str, session: str = Depends(current_session)):
    readable_analysis(request, analysis_id, session)
    return {"messages": request.app.state.db.get_chats(analysis_id, session)}


# Anyone can open an arXiv report, so a first visitor gets a session here to keep their chat private.
@router.post("/chat/{analysis_id}")
def ask(request: Request, analysis_id: str, body: Question, session: str = Depends(ensure_session)):
    state = request.app.state
    analysis = readable_analysis(request, analysis_id, session)
    question = " ".join(body.question.split())
    if not question:
        raise ApiError(422, "empty_question", "Type a question first.")
    if len(question) > MAX_QUESTION:
        raise ApiError(422, "long_question", f"Keep the question under {MAX_QUESTION} characters.")
    if analysis["status"] != "done":
        raise ApiError(409, "not_ready", "You can ask questions once the report is ready.")

    earlier = [
        Exchange(question=chat["question"], answer=" ".join(part["text"] for part in chat["answer"]["statements"]))
        for chat in state.db.get_chats(analysis_id, session)[-EARLIER_EXCHANGES:]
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
        raise ApiError(503, "no_answer", f"No answer this time. {error} Try again in a minute.") from error
    except Exception as error:
        log.exception("Chat about %s failed", analysis_id)
        raise ApiError(500, "chat_failed", "Something went wrong while answering. Try again.") from error
    answer = result["answer"].model_dump()
    return {"id": state.db.add_chat(analysis_id, session, question, answer), "question": question, "answer": answer}
