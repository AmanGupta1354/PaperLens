"""Finds sections a paper should have. Plain code looks; the second look handles unusual names."""

import re

from ...papers.parser import AFTER_REFERENCES, ParsedPaper
from . import CheckResult, Finding

# name, headings that count, words in the text that count, severity, what to add
EXPECTED = [
    ("abstract", r"abstract|summary", r"(?m)^\s*(?:abstract|summary)\b", "medium",
     "Add a short abstract with the problem, the method and the main result."),
    ("introduction", r"introduction|motivation|overview", None, "medium",
     "Add an introduction that explains the problem, why it matters and what the paper contributes."),
    ("related work", r"related|prior|previous|background|literature|state of the art|existing", None, "medium",
     "Add a section that compares this work with earlier approaches and says what is different."),
    ("method", r"method|approach|model|framework|algorithm|architecture|design|implementation|technique|theory|"
     r"material|proposed|system|procedure|process|computation|formulation", None, "high",
     "Add a section that explains the method in enough detail to repeat it."),
    ("results", r"result|experiment|evaluation|finding|performance|analysis|case stud|benchmark|comparison", None, "high",
     "Add a results section with the measurements that support the conclusions."),
    ("limitations", r"limitation|threats? to validity|weakness",
     r"(?i)\blimitations?\b|threats? to validity|\bwe (?:did|do|have) not (?:test|evaluate|consider|study|address|cover)", "medium",
     "Add a paragraph on what the study doesn't cover and where the method may fail."),
    ("conclusion", r"conclu|closing|final remarks|summary|discussion and future", None, "medium",
     "Add a conclusion that answers the question raised in the introduction."),
]
TOPICS = {
    "abstract": "summary of the problem, method and main result",
    "introduction": "why this problem matters and what this paper contributes",
    "related work": "earlier work by other authors and how this paper differs",
    "method": "how the proposed method works step by step",
    "results": "measured results of the experiments",
    "limitations": "limitations, weaknesses or cases the method doesn't handle",
    "conclusion": "in conclusion, what the paper has shown",
}


def check_sections(paper: ParsedPaper) -> CheckResult:
    headings = [section.title for section in paper.sections if section.title not in ("Front matter", AFTER_REFERENCES)]
    body = "\n".join(part.text for section in paper.sections if not section.is_references for part in section.parts)
    findings = []
    for name, heading, words, severity, fix in EXPECTED:
        if any(re.search(heading, title, re.IGNORECASE) for title in headings):
            continue
        if words and re.search(words, body, re.IGNORECASE):
            continue
        findings.append(Finding(
            check="sections", type=f"No {name} section", severity=severity, fix=fix,
            problem=f"The paper has no section for its {name}." if name in ("results", "limitations") else f"The paper has no {name}.",
            look_for=TOPICS[name],
        ))
    if not any(section.is_references for section in paper.sections):
        findings.append(Finding(
            check="sections", type="No reference list", severity="high", certain=True,
            problem="No reference list was found, so readers can't check the sources.",
            fix="Add a section titled References that lists every work you cite.",
        ))
    count = len(headings)
    return CheckResult(findings=findings, note=f"{count} heading{'' if count == 1 else 's'} read")
