"""Chooses which paper text a model reads, within its input limit."""

import re

from ..papers.parser import ParsedPaper, Section

# Cautious, because formulas and tables use more tokens than plain English.
CHARS_PER_TOKEN = 3.2
PROMPT_TOKENS = 1000
MIN_USEFUL_CHARS = 200

KEY_SECTIONS = re.compile(
    r"abstract|introduction|method|approach|data|experiment|evaluation|result|limitation|discussion|conclusion|future",
    re.IGNORECASE,
)
MINOR_SECTIONS = re.compile(r"appendi|supplement|acknowledg|ethic|impact|related work|background", re.IGNORECASE)


def _weight(section: Section) -> float:
    if section.title == "Front matter" or section.title.lower() == "abstract":
        return 4
    if MINOR_SECTIONS.search(section.title):
        return 0.4
    return 3 if KEY_SECTIONS.search(section.title) else 1


def _length(section: Section) -> int:
    return len(section.title) + sum(len(part.text) + 12 for part in section.parts)


def select_text(paper: ParsedPaper, max_input_tokens: int) -> tuple[str, bool]:
    """Return (text with page marks, whether anything was left out).

    The reference list is never sent. When the rest doesn't fit, every section
    gets a share of the space, with larger shares for the key sections.
    """
    budget = max(1000, int((max_input_tokens - PROMPT_TOKENS) * CHARS_PER_TOKEN))
    sections = [section for section in paper.sections if not section.is_references and section.parts]
    allowed = {id(section): _length(section) for section in sections}
    shortened = sum(allowed.values()) > budget

    if shortened:
        remaining, weight_left = float(budget), sum(map(_weight, sections))
        # Short sections first, so the space they don't need goes to longer ones.
        for section in sorted(sections, key=lambda s: _length(s) / _weight(s)):
            share = remaining * _weight(section) / weight_left
            take = min(_length(section), int(share))
            allowed[id(section)] = take
            remaining -= take
            weight_left -= _weight(section)

    output: list[str] = []
    for section in sections:
        room = allowed[id(section)]
        if room < min(MIN_USEFUL_CHARS, _length(section)):
            continue
        output.append(f"\n## {section.title}")
        for part in section.parts:
            if room <= 0:
                break
            output.append(f"[page {part.number}]\n{part.text[:room]}")
            room -= len(part.text) + 12
        if room < 0:
            output.append("[rest of this section left out]")
    return "\n".join(output).strip(), shortened
