"""Writes the overview: problem, method, dataset, results and limitations."""

from collections.abc import Callable

from pydantic import BaseModel, Field, model_validator

from ..llm.client import LLMClient
from ..llm.prompting import wrap_paper
from ..llm.providers import Provider
from ..papers.parser import ParsedPaper
from .evidence import QUOTE_RULES, Evidence, confirm_quotes
from .reading import select_text


class OverviewField(BaseModel):
    # Models answer in this order, so the quotes come before the summary built on them.
    found: bool
    evidence: list[Evidence]
    summary: str


class OverviewAnswer(OverviewField):
    """What a model must send. Some skip the quotes when they can, so the schema asks for one."""

    evidence: list[Evidence] = Field(json_schema_extra={"minItems": 1})

    @model_validator(mode="after")
    def needs_evidence(self):
        if self.found and not any(item.quote.strip() for item in self.evidence):
            raise ValueError("evidence is empty: copy 1 to 3 exact quotes from the paper")
        return self


class Overview(BaseModel):
    problem: OverviewField
    method: OverviewField
    dataset: OverviewField
    results: OverviewField
    limitations: OverviewField


class OverviewRequest(BaseModel):
    problem: OverviewAnswer
    method: OverviewAnswer
    dataset: OverviewAnswer
    results: OverviewAnswer
    limitations: OverviewAnswer


FIELDS = tuple(Overview.model_fields)

SYSTEM = """You summarise research papers for readers who will check your work against the original.

Fill in five fields:
- problem: what question or gap the paper addresses, and why it matters.
- method: what the authors did, including the key idea that makes it work.
- dataset: the data, participants or materials used, with sizes when given.
- results: the main findings, with the most important numbers and what they are compared to.
- limitations: weaknesses the authors themselves admit. Don't add your own.

For each field:
- found: true if the paper covers this field. If it doesn't, set found to false, summary to "" and evidence to one entry with page 0 and quote "".
- evidence: first find the 1 to 3 lines in the paper that best answer the field. {quote_rules}
- summary: then write 1 to 4 plain sentences, under 90 words, based on those lines. Use only what the paper says.

{data_rule}"""


TASK = "Write the five-field overview of this paper. Every field you mark as found needs 1 to 3 exact quotes."


def write_overview(
    paper: ParsedPaper, llm: LLMClient, on_provider: Callable[[Provider, str | None], None]
) -> tuple[Overview, Provider, bool]:
    """Return the overview, who wrote it, and whether the paper was shortened."""
    shortened = False

    def build_prompt(max_input_tokens: int) -> tuple[str, str]:
        nonlocal shortened
        text, shortened = select_text(paper, max_input_tokens)
        rule, wrapped = wrap_paper(text)
        return SYSTEM.format(quote_rules=QUOTE_RULES, data_rule=rule), f"{wrapped}\n\n{TASK}"

    answer, provider = llm.ask(OverviewRequest, build_prompt, on_provider)
    return Overview.model_validate(answer.model_dump()), provider, shortened


def check_quotes(overview: Overview, paper: ParsedPaper) -> tuple[Overview, int, int]:
    """Drop quotes that aren't on the page they cite, and show the rest in the paper's own words.

    Returns (overview, kept, dropped).
    """
    pages = {page.number: page.text for page in paper.pages}
    checked = overview.model_copy(deep=True)
    kept = dropped = 0
    for name in FIELDS:
        field: OverviewField = getattr(checked, name)
        if not field.found or not field.summary.strip():
            field.found, field.summary, field.evidence = False, "", []
            continue
        field.evidence, missed = confirm_quotes(field.evidence, pages)
        kept += len(field.evidence)
        dropped += missed
    return checked, kept, dropped
