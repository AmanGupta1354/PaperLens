"""Names what a paper does well. Only for arXiv papers, where the reader isn't the author."""

from typing import Literal

from pydantic import BaseModel, Field

from ...llm.client import LLMClient
from ...papers.parser import ParsedPaper
from . import CheckResult, Finding, Strength
from .judgement import OnProvider, ask_about_paper
from .methodology import LABELS

MAX_STRENGTHS = 5
MethodAspect = Literal["baselines", "ablation", "data_leakage", "repeated_runs", "measures", "repeatability"]


class StrengthItem(BaseModel):
    # The quote comes first, so the model has to find it before it praises anything.
    page: int
    quote: str
    shown_by: Literal["work_done", "authors_say_so"]
    aspect: MethodAspect | Literal["limitations", "results", "idea", "explanation"]
    title: str
    why: str


class StrengthsAnswer(BaseModel):
    strengths: list[StrengthItem] = Field(json_schema_extra={"minItems": 3})


SYSTEM = """You are a fair, experienced peer reviewer. Name what this paper does well, so a reader knows what they can rely on.

Give the 3 to 6 most important strengths, strongest first:
- page and quote: first find the line that shows the strength.
- shown_by: work_done if the line reports something the authors did, measured, compared, proved or shared. authors_say_so if it only praises the work, such as "our novel method is powerful".
- aspect: baselines (fair comparison with good alternatives), ablation (shows what each part adds), data_leakage (clean split of training and test data), repeated_runs (repeats, spread or tests), measures (well-chosen measures), repeatability (enough detail, code or data to repeat it), limitations (honest about weak points), results (strong or useful findings), idea (a new and sensible approach) or explanation (clear writing or proof).
- title: a label of 2 to 5 words, such as "Fair comparison".
- why: what the authors did and why it helps the reader trust or use the work, in at most 35 words. Be specific to this paper.
Don't flatter. Leave out anything you can't point to, and anything every paper does."""


def find_strengths(paper: ParsedPaper, llm: LLMClient, on_provider: OnProvider) -> CheckResult:
    answer, provider, shortened = ask_about_paper(
        StrengthsAnswer, SYSTEM, "List this paper's main strengths.", paper, llm, on_provider
    )
    strengths = [
        Strength(aspect=item.aspect, title=item.title.strip().rstrip("."), why=item.why, page=item.page, quote=item.quote)
        for item in answer.strengths
        if item.shown_by == "work_done" and item.title.strip() and item.why.strip()
    ]
    count = len(answer.strengths)
    return CheckResult(
        strengths=strengths, note=f"{count} possible strength{'' if count == 1 else 's'} considered",
        providers=[provider.label], shortened=shortened,
    )


def without_conflicts(strengths: list[Strength], findings: list[Finding]) -> list[Strength]:
    """Don't praise what the same report criticises."""
    criticised = {name for name, labels in LABELS.items() for finding in findings if finding.type in labels}
    if any(finding.type == "No limitations section" for finding in findings):
        criticised.add("limitations")
    lines = [" ".join(finding.quote.lower().split()) for finding in findings if finding.quote]

    def fits(strength: Strength) -> bool:
        line = " ".join(strength.quote.lower().split())
        return strength.aspect not in criticised and not any(line in other or other in line for other in lines)

    return [strength for strength in strengths if fits(strength)][:MAX_STRENGTHS]
