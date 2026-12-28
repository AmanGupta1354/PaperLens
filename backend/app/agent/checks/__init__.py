"""The review checks. Each one is its own step and reports findings in the same shape."""

from typing import Literal

from pydantic import BaseModel

Severity = Literal["high", "medium", "low"]
SEVERITIES: tuple[Severity, ...] = ("high", "medium", "low")

# (key, progress label)
CHECKS = [
    ("sections", "Looking for missing sections"),
    ("references", "Matching citations to the reference list"),
    ("numbers", "Comparing numbers in the text with the tables"),
    ("clarity", "Looking for unclear writing"),
    ("claims", "Testing claims against the evidence"),
    ("methodology", "Reviewing the methodology"),
]


class Finding(BaseModel):
    check: str
    type: str
    severity: Severity
    problem: str
    fix: str
    # Both are None when something is absent from the paper, so there is no line to quote.
    page: int | None = None
    quote: str | None = None
    # What the paper would talk about if an "absent" finding were wrong.
    look_for: str = ""
    # True when plain code proved it, so no second look is needed.
    certain: bool = False


class CheckResult(BaseModel):
    findings: list[Finding] = []
    note: str = ""  # what was checked, for the reader
    providers: list[str] = []
    shortened: bool = False
