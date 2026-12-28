"""Finds writing that readers may misunderstand. Code picks out likely lines and a model judges them."""

import re
from typing import Literal

from pydantic import BaseModel, Field

from ...llm.client import LLMClient
from ...papers.parser import ParsedPaper
from . import CheckResult, Finding
from .judgement import OnProvider, ask_about_paper
from .sentences import Sentence, split_sentences

LONG_SENTENCE = 45
MAX_FINDINGS = 6
WELL_KNOWN = set(
    "AI API CPU GPU RAM ROM PDF URL HTTP HTML XML JSON SQL USB OS PC ID US USA UK EU UN DNA RNA MRI CT PCR IEEE ACM ISO "
    "II III IV VI VII VIII IX OK AM PM GB MB KB TB HZ KHZ MHZ GHZ CM MM KM KG MS FIG TABLE RGB IP TCP UDP".split()
)


class UnclearLine(BaseModel):
    page: int
    quote: str
    type: Literal["Contradiction", "Unclear reference", "Undefined term", "Vague amount", "Tangled sentence"]
    problem: str
    effect: Literal["contradicts", "misleads", "slows", "fine"]
    fix: str


class ClarityAnswer(BaseModel):
    lines: list[UnclearLine] = Field(json_schema_extra={"minItems": 3})


SYSTEM = """You are an experienced editor who helps researchers write clearly.

Pick the 3 to 8 lines of this paper that readers are most likely to misunderstand. Look for:
- Contradiction: statements that conflict with each other in different places
- Unclear reference: "it", "this" or "the former" when it isn't clear what is meant
- Undefined term: a term or abbreviation that readers in this field may not know, used without an explanation
- Vague amount: words such as "several" or "much better" where a number is needed
- Tangled sentence: a sentence so long or knotted that it must be read twice

For each line:
- type: the kind of problem, from the list above.
- problem: what a reader would get wrong or stumble over.
- effect: contradicts (it conflicts with another line in the paper; name that page in the problem), misleads (a careful reader could take the wrong meaning), slows (correct but hard to read), or fine (good enough as it is). Be honest: in a well-written paper most lines are fine.
- fix: the sentence rewritten, or exactly what to add.
Don't report spelling, formatting, or matters of taste. Other reviewers handle missing evidence, methods, references and tables, so leave those out."""

_SEVERITY = {"contradicts": "high", "misleads": "medium", "slows": "low"}


def _undefined_abbreviations(sentences: list[Sentence]) -> list[str]:
    """Abbreviations that never appear next to brackets, where a paper would explain them."""
    text = " ".join(sentence.text for sentence in sentences)
    words = dict.fromkeys(word.rstrip("s") for word in re.findall(r"(?<![\w-])[A-Z]{2,6}s?(?![\w-])", text))
    return [
        word for word in words
        if word not in WELL_KNOWN and not re.search(rf"\([^()]*\b{word}s?\b[^()]*\)|\b{word}s?\s*\(", text)
    ]


def _hints(sentences: list[Sentence], unexplained: list[str]) -> str:
    longest = sorted(
        (sentence for sentence in sentences if LONG_SENTENCE <= len(sentence.text.split()) <= 120),
        key=lambda sentence: -len(sentence.text.split()),
    )[:5]
    lines = [f"[page {item.page}] ({len(item.text.split())} words) {item.text}" for item in longest]
    if unexplained:
        lines.append(f"Abbreviations that may never be spelled out: {', '.join(unexplained[:10])}")
    return "\n".join(lines)


def check_clarity(paper: ParsedPaper, llm: LLMClient, on_provider: OnProvider) -> CheckResult:
    sentences = split_sentences(paper)
    unexplained = _undefined_abbreviations(sentences)
    answer, provider, shortened = ask_about_paper(
        ClarityAnswer, SYSTEM, "List the lines readers are most likely to misunderstand.", paper, llm, on_provider,
        _hints(sentences, unexplained),
    )
    findings = [
        Finding(check="clarity", type=line.type, severity=_SEVERITY[line.effect], page=line.page, quote=line.quote,
                problem=line.problem, fix=line.fix,
                # The model finds it unclear and code finds no explanation anywhere, so both agree.
                certain=line.type == "Undefined term" and any(re.search(rf"\b{word}s?\b", line.quote) for word in unexplained))
        for line in answer.lines
        # Fewer than five words is code, a formula or a label, not writing.
        if line.effect != "fine" and len(re.findall(r"[^\W\d_]{2,}", line.quote)) >= 5
    ]
    return CheckResult(
        findings=findings[:MAX_FINDINGS], note=f"{len(sentences)} sentences read", providers=[provider.label], shortened=shortened
    )
