"""Splits a paper into sentences that remember their page and section."""

import re
from dataclasses import dataclass

from ...papers.parser import ParsedPaper
from ...papers.tables import CAPTION, FIGURE

_ABBREVIATION = re.compile(
    r"(?:\b(?:et al|e\.g|i\.e|etc|vs|cf|resp|approx|fig|figs|tab|eq|eqs|sec|ref|refs|no|dr|prof|st)|\b[A-Z])\.$", re.IGNORECASE
)
_END = re.compile(r"[.!?][\"'\u201d\u2019)\]]*\s+(?=[\"'\u201c(\[]?[A-Z\[])")


@dataclass
class Sentence:
    text: str
    page: int
    section: str


def _is_prose(line: str) -> bool:
    """Leave out table rows, captions, page numbers and tables of contents."""
    if re.search(r"\.{5}|(?:\. ){5}", line):
        return False
    if CAPTION.match(line) and not re.match(r"^\w+\.?\s+\w+\s+[a-z]", line):
        return False
    if FIGURE.match(line) and re.match(r"^\w+\.?\s+\d+\s*[:.]", line):
        return False
    words = re.findall(r"[^\W\d_]{2,}", line)
    numbers = re.findall(r"\d+(?:\.\d+)?", line)
    return bool(words) and len(numbers) <= len(words)


def join_lines(text: str) -> str:
    text = re.sub(r"(?<=[^\W\d_])-\s*\n\s*(?=[a-z])", "", text)
    return " ".join(text.split())


def split_sentences(paper: ParsedPaper) -> list[Sentence]:
    found: list[Sentence] = []
    for section in paper.sections:
        if section.is_references:
            continue
        for part in section.parts:
            text = join_lines("\n".join(line for line in part.text.splitlines() if _is_prose(line)))
            start = 0
            for match in _END.finditer(text):
                if _ABBREVIATION.search(text[start:match.start() + 1]):
                    continue
                found.append(Sentence(text[start:match.end()].strip(), part.number, section.title))
                start = match.end()
            if text[start:].strip():
                found.append(Sentence(text[start:].strip(), part.number, section.title))
    return found
