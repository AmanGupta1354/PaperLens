"""Splits a paper into short passages, each from a single page."""

import re

from pydantic import BaseModel

from ..papers.parser import ParsedPaper

TARGET_CHARS = 700
MAX_CHARS = 1100
OVERLAP_LINES = 2
_SENTENCE_END = re.compile(r"[.!?:][\"')\]]?$")


class Passage(BaseModel):
    number: int
    page: int
    section: str
    text: str


def split_paper(paper: ParsedPaper) -> list[Passage]:
    """Cut at the end of a sentence where possible, and repeat a little text between neighbours."""
    passages: list[Passage] = []

    def add(section: str, page: int, lines: list[str]) -> None:
        text = "\n".join(lines).strip()
        if len(text) >= 20:
            passages.append(Passage(number=len(passages), page=page, section=section, text=text))

    for section in paper.sections:
        for part in section.parts:
            lines: list[str] = []
            fresh = 0  # lines not yet in any passage
            for line in part.text.splitlines():
                lines.append(line)
                fresh += 1
                size = sum(map(len, lines)) + len(lines)
                if size >= MAX_CHARS or (size >= TARGET_CHARS and _SENTENCE_END.search(line)):
                    add(section.title, part.number, lines)
                    lines, fresh = lines[-OVERLAP_LINES:], 0
            if fresh:
                add(section.title, part.number, lines)
    return passages
