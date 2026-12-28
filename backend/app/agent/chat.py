"""Answers questions about one paper: search it, answer, check the quotes, and look again if needed."""

from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, model_validator

from ..llm.client import LLMClient
from ..llm.prompting import wrap_paper
from ..papers.parser import ParsedPaper
from ..retrieval.passages import Passage
from ..retrieval.store import PassageStore
from .evidence import QUOTE_RULES, Evidence, confirm_quotes
from .reading import CHARS_PER_TOKEN, PROMPT_TOKENS, select_text

PASSAGES = 8
EARLIER_EXCHANGES = 3
MAX_STATEMENTS = 5

SYSTEM = """You answer questions about one research paper. The reader will check every answer against the paper.

You get {material}, and a question. Choose the verdict first:
- answered: the text answers the question, fully or in part.
- not_in_text: the question is about this paper or its subject, but the text doesn't answer it.
- off_topic: the question has nothing to do with this paper.

A question that assumes something the paper never mentions is not_in_text, not off_topic.

Use only the text you are given. Never answer from general knowledge, even when you're sure. If the question assumes something the paper contradicts, the verdict is answered: say what the paper says instead.

If the verdict is answered, give 1 to 4 statements. For each statement:
- evidence: first find the 1 to 3 lines that support it. {quote_rules}
- text: then write one or two plain sentences based on those lines, answering the question directly. Don't mention pages, quotes or "the text". If only part of the question is answered, cover only that part.

For any other verdict, give one statement with text "" and one evidence entry with page 0 and quote "".

{data_rule}"""


class Statement(BaseModel):
    evidence: list[Evidence] = Field(json_schema_extra={"minItems": 1})
    text: str


class ChatReply(BaseModel):
    verdict: Literal["answered", "not_in_text", "off_topic"]
    statements: list[Statement] = Field(json_schema_extra={"minItems": 1})

    @model_validator(mode="after")
    def needs_statements(self):
        if self.verdict == "answered" and not any(
            item.text.strip() and any(line.quote.strip() for line in item.evidence) for item in self.statements
        ):
            raise ValueError("an answer needs at least one statement with text and an exact quote")
        return self


class Exchange(BaseModel):
    question: str
    answer: str


class Answer(BaseModel):
    outcome: Literal["answered", "not_found", "unconfirmed", "off_topic"]
    statements: list[Statement] = []
    # Statements left out because none of their quotes could be confirmed.
    removed: int = 0
    # How much was read before answering.
    read: Literal["passages", "part", "whole"]
    provider: str


class ChatState(TypedDict, total=False):
    analysis_id: str
    paper: ParsedPaper
    question: str
    history: list[Exchange]
    passages: list[Passage]
    covers_paper: bool
    answer: Answer


def build_chat_graph(store: PassageStore, quick: LLMClient, thorough: LLMClient):
    """`quick` answers from a few passages. `thorough` reads the whole paper."""

    def search(state: ChatState) -> ChatState:
        passages = store.ensure(state["analysis_id"], state["paper"])
        queries = [state["question"]]
        if state["history"]:
            # "Why does that happen?" only makes sense next to the question before it.
            queries.append(f"{state['history'][-1].question} {state['question']}")
        ranked = [store.search(state["analysis_id"], query, PASSAGES) for query in queries]
        # The abstract helps with broad questions, which match no passage in particular.
        chosen = [passage.number for passage in passages if passage.section.lower() == "abstract"][:1]
        for group in zip(*ranked, strict=False):
            chosen.extend(group)
        # Best first, so a model with little room loses the weakest passages.
        numbers = list(dict.fromkeys(chosen))[: PASSAGES + 1]
        return {"passages": [passages[number] for number in numbers], "covers_paper": len(numbers) == len(passages)}

    def answer_from_passages(state: ChatState) -> ChatState:
        def text(max_input_tokens: int) -> tuple[str, bool]:
            room = (max_input_tokens - PROMPT_TOKENS) * CHARS_PER_TOKEN
            chosen: list[Passage] = []
            for passage in state["passages"]:
                room -= len(passage.text) + len(passage.section) + 20
                if room < 0 and chosen:
                    break
                chosen.append(passage)
            chosen.sort(key=lambda passage: passage.number)
            blocks = [f"## {passage.section}\n[page {passage.page}]\n{passage.text}" for passage in chosen]
            return "\n\n".join(blocks), len(chosen) < len(state["passages"])

        answer = _answer(quick, state, text, "passages from the paper that may be relevant")
        if state["covers_paper"] and answer.read == "whole":
            return {"answer": answer}
        return {"answer": answer.model_copy(update={"read": "passages"})}

    def read_whole_paper(state: ChatState) -> ChatState:
        answer = _answer(thorough, state, lambda limit: select_text(state["paper"], limit), "the paper")
        if answer.outcome == "off_topic":
            # Models disagree on what counts as off topic. After this read, "not in the paper" is what we know.
            answer.outcome = "not_found"
        return {"answer": answer}

    def next_step(state: ChatState) -> str:
        answer = state["answer"]
        settled = answer.outcome in ("answered", "off_topic") or answer.read == "whole"
        return END if settled else "read_whole_paper"

    graph = StateGraph(ChatState)
    graph.add_node("search", search)
    graph.add_node("answer_from_passages", answer_from_passages)
    graph.add_node("read_whole_paper", read_whole_paper)
    graph.add_edge(START, "search")
    graph.add_edge("search", "answer_from_passages")
    graph.add_conditional_edges("answer_from_passages", next_step, ["read_whole_paper", END])
    graph.add_edge("read_whole_paper", END)
    return graph.compile()


def _answer(llm: LLMClient, state: ChatState, get_text, material: str) -> Answer:
    """Ask once and keep only statements backed by a confirmed quote."""
    shortened = False

    def build_prompt(max_input_tokens: int) -> tuple[str, str]:
        nonlocal shortened
        # Earlier answers repeat the paper's words, so they are wrapped as data too.
        earlier = "\n".join(
            f"Reader: {item.question}\nAnswer: {item.answer}" for item in state["history"][-EARLIER_EXCHANGES:]
        )[-3000:]
        spare = int(len(earlier) / CHARS_PER_TOKEN)
        text, shortened = get_text(max_input_tokens - spare)
        if earlier:
            text = f"{text}\n\n## Earlier in this conversation (not part of the paper, never quote it)\n{earlier}"
        rule, wrapped = wrap_paper(text)
        system = SYSTEM.format(material=material, quote_rules=QUOTE_RULES, data_rule=rule)
        return system, f"{wrapped}\n\nQuestion: {state['question']}"

    reply, provider = llm.ask(ChatReply, build_prompt)
    result = Answer(outcome="not_found", read="part" if shortened else "whole", provider=provider.label)
    if reply.verdict == "off_topic":
        result.outcome = "off_topic"
    if reply.verdict != "answered":
        return result

    pages = {page.number: page.text for page in state["paper"].pages}
    for statement in reply.statements[:MAX_STATEMENTS]:
        if not statement.text.strip():
            continue
        good, _ = confirm_quotes(statement.evidence, pages)
        if good:
            result.statements.append(Statement(text=statement.text.strip(), evidence=good))
        else:
            result.removed += 1
    result.outcome = "answered" if result.statements else "unconfirmed"
    return result
