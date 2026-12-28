"""Tests the paper's strongest claims against its own evidence."""

import re
from typing import Literal

from pydantic import BaseModel, Field

from ...llm.client import LLMClient
from ...papers.parser import ParsedPaper
from . import CheckResult, Finding, Severity
from .judgement import OnProvider, ask_about_paper
from .sentences import Sentence, split_sentences

STRONG = re.compile(
    r"\b(?:first|novel|state[- ]of[- ]the[- ]art|significant(?:ly)?|outperform\w*|always|never|guarantee\w*|prove[sn]?|best|"
    r"superior|robust|optimal|any|every|all|completely|eliminat\w*|clearly|obviously|undoubtedly|universal\w*|generali[sz]\w*|"
    r"demonstrat\w*|confirm\w*|causes?|leads? to)\b", re.IGNORECASE,
)
CITED = re.compile(r"\[[\w+,;\s\u2013-]{1,40}\]|\bet al\b|\((?:[^()]*\b(?:19|20)\d{2}[a-z]?)\)|\b(?:tables?|figures?|figs?\.|sections?)\s+\d", re.IGNORECASE)
# A claim with a source is about other work, and a careful "may" doesn't need proof.
SOURCED = re.compile(r"\[[\w+,;\s\u2013-]{1,40}\]|\bet al\b|\((?:[^()]*\b(?:19|20)\d{2}[a-z]?)\)")
HEDGED = re.compile(r"\b(?:may|might|could|possibly|perhaps|we did not|we have not)\b", re.IGNORECASE)
MAX_FINDINGS = 6
NEEDS_EVIDENCE = ("result", "comparison", "generality", "novelty", "importance")


class Claim(BaseModel):
    page: int
    quote: str
    # Named first, because only the first five need evidence.
    kind: Literal["result", "comparison", "generality", "novelty", "importance", "description", "question_or_scope", "plan"]
    evidence: str
    verdict: Literal["supported", "overstated", "unsupported"]
    type: str
    problem: str
    fix: str


class ClaimsAnswer(BaseModel):
    claims: list[Claim] = Field(json_schema_extra={"minItems": 4})


SYSTEM = """You are a careful peer reviewer. You test whether a paper's claims are backed by its own evidence.

Pick the 4 to 8 most important claims the authors make about their own work. Include the strongest ones in the abstract and the conclusion. For each claim:
- kind: result (what was found), comparison (better or worse than something), generality (where or when it works), novelty (being first or new), importance (why it matters), description (what the authors did, built, collected or set up), question_or_scope (what the paper asks or focuses on), or plan (future work). Prefer the first five.
- evidence: first search the whole paper for what backs it: a result, table, proof, argument or citation, with its page. If you find nothing, say what is missing.
- verdict:
  - supported: the paper gives evidence that fits the claim.
  - overstated: there is evidence, but the claim goes further, for example "always", "any city" or "significantly" without a test.
  - unsupported: the paper gives no evidence for it at all.
- type: a label of 2 to 4 words, such as "Claim without evidence" or "Too general".
- problem: for overstated and unsupported claims, what goes beyond the evidence. Otherwise "".
- fix: for overstated and unsupported claims, what to add or how to reword it. Otherwise "".
Judge fairly: most claims in a good paper are supported. Only pick statements about how good, new, general or important the work or its results are."""


def _hints(sentences: list[Sentence]) -> str:
    strong = [s for s in sentences if len(STRONG.findall(s.text)) >= 1 and not CITED.search(s.text) and not re.search(r"\d", s.text)]
    strong.sort(key=lambda s: -len(STRONG.findall(s.text)))
    return "\n".join(f"[page {item.page}] {item.text[:300]}" for item in strong[:10])


def _worth_reporting(claim: Claim) -> bool:
    if claim.verdict == "supported" or claim.kind not in NEEDS_EVIDENCE or not claim.problem.strip():
        return False
    return not HEDGED.search(claim.quote) and (claim.kind == "novelty" or not SOURCED.search(claim.quote))


def _severity(claim: Claim) -> Severity:
    """What was found and where it holds matters more than being new or important."""
    central = claim.kind in ("result", "comparison", "generality")
    if claim.verdict == "unsupported":
        return "high" if central else "medium"
    return "medium" if central else "low"


def check_claims(paper: ParsedPaper, llm: LLMClient, on_provider: OnProvider) -> CheckResult:
    answer, provider, shortened = ask_about_paper(
        ClaimsAnswer, SYSTEM, "Test the most important claims of this paper.", paper, llm, on_provider,
        _hints(split_sentences(paper)),
    )
    findings = [
        Finding(check="claims", type=claim.type, severity=_severity(claim),
                page=claim.page, quote=claim.quote, problem=claim.problem, fix=claim.fix)
        for claim in answer.claims if _worth_reporting(claim)
    ]
    count = len(answer.claims)
    return CheckResult(
        findings=findings[:MAX_FINDINGS], note=f"{count} main claim{'' if count == 1 else 's'} tested",
        providers=[provider.label], shortened=shortened,
    )
