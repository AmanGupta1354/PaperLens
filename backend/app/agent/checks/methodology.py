"""Reviews how the study was done: baselines, ablation, data leakage and more."""

from typing import Literal

from pydantic import BaseModel

from ...llm.client import LLMClient
from ...papers.parser import ParsedPaper
from . import CheckResult, Finding, Severity
from .judgement import OnProvider, ask_about_paper


class Aspect(BaseModel):
    # In this order, so the model looks before it judges.
    what_the_paper_does: str
    page: int
    quote: str
    verdict: Literal["fine", "flawed", "missing", "not_relevant"]
    severity: Severity
    look_for: str
    problem: str
    fix: str


class MethodologyAnswer(BaseModel):
    kind_of_paper: Literal["experiment", "theory", "survey", "system", "other"]
    baselines: Aspect
    ablation: Aspect
    data_leakage: Aspect
    repeated_runs: Aspect
    measures: Aspect
    repeatability: Aspect


# (label when flawed, label when missing)
LABELS = {
    "baselines": ("Weak baseline", "No baseline"),
    "ablation": ("Weak ablation study", "No ablation study"),
    "data_leakage": ("Possible data leakage", "Data split not explained"),
    "repeated_runs": ("Results may be chance", "No repeated runs"),
    "measures": ("Unsuitable measure", "Measure not explained"),
    "repeatability": ("Hard to repeat", "Setup not described"),
}

SYSTEM = """You are a careful peer reviewer who judges how a study was carried out.

First decide what kind of paper this is. Then judge six aspects:
- baselines: is the method compared with sensible, current alternatives under the same conditions?
- ablation: if the method has several parts, does the paper show what each part contributes?
- data_leakage: could test data have influenced training or tuning? Look for tuning on the test set, preprocessing or oversampling before the split, and the same people, places or times in both sets.
- repeated_runs: are results repeated or given with spread, confidence or a test, where chance matters?
- measures: do the chosen measures answer the paper's question, for example accuracy on very unbalanced data?
- repeatability: are data, settings and steps described well enough to repeat the work?

For each aspect:
- what_the_paper_does: first look through the whole paper and say what it does about this, in one sentence.
- verdict:
  - fine: handled well enough for this kind of paper.
  - flawed: the paper does something that weakens its results. Give the exact line that shows it in page and quote.
  - missing: the paper should cover this but never does. Set page to 0 and quote to "".
  - not_relevant: this doesn't apply, for example an ablation for a proof or a survey.
- severity: high if it could change the conclusions, medium if it weakens them, low if it is only good practice.
- look_for: for missing, the words the paper would use if it did cover this. Otherwise "".
- problem and fix: for flawed and missing. Otherwise "".
Judge fairly. Don't ask for work outside the paper's scope, and only report flaws you can point to."""


def check_methodology(paper: ParsedPaper, llm: LLMClient, on_provider: OnProvider) -> CheckResult:
    answer, provider, shortened = ask_about_paper(
        MethodologyAnswer, SYSTEM, "Judge the six aspects of this paper's methodology.", paper, llm, on_provider
    )
    findings, judged = [], 0
    for name, (flawed, missing) in LABELS.items():
        aspect: Aspect = getattr(answer, name)
        judged += aspect.verdict != "not_relevant"
        if aspect.verdict not in ("flawed", "missing") or not aspect.problem.strip():
            continue
        absent = aspect.verdict == "missing"
        findings.append(Finding(
            check="methodology", type=missing if absent else flawed, severity=aspect.severity,
            page=None if absent else aspect.page, quote=None if absent else aspect.quote,
            look_for=(aspect.look_for or name.replace("_", " ")) if absent else "",
            problem=aspect.problem, fix=aspect.fix,
        ))
    return CheckResult(
        findings=findings, note=f"{judged} of {len(LABELS)} aspects apply to this paper",
        providers=[provider.label], shortened=shortened,
    )
