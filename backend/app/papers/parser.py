"""Turns a PDF into page text, sections and tables."""

import re
from collections import Counter
from pathlib import Path

import pymupdf
from pydantic import BaseModel

from .intake import MUPDF_LOCK
from .tables import Piece, Table, choose_tables, find_on_page, join_spans

KNOWN_HEADINGS = {
    "abstract", "introduction", "background", "related work", "related works", "preliminaries",
    "method", "methods", "methodology", "approach", "materials and methods", "model",
    "data", "dataset", "datasets", "experiments", "experimental setup", "experimental results",
    "evaluation", "results", "results and discussion", "analysis", "ablation study", "ablation studies",
    "discussion", "limitations", "limitations and future work", "future work", "conclusion",
    "conclusions", "conclusion and future work", "acknowledgments", "acknowledgements",
    "acknowledgement", "acknowledgment", "references", "bibliography", "appendix",
    "supplementary material", "broader impact", "ethics statement",
}
NUMBER = re.compile(r"^(?:(?P<arabic>\d{1,2}(?:\.\d{1,2}){0,3})\.?|(?P<roman>[IVX]{1,5})\.|(?P<letter>[A-Z])\.?)\s+(?=\S)")
REFERENCES = {"references", "bibliography", "literature cited", "works cited"}
TRAILING_PAGE = re.compile(r"[\s.]*\d+$")
# Tables and figures often end up behind or between the references. They aren't references.
FLOAT_CAPTION = re.compile(r"^(?:table|figure|fig\.)\s+(?:\d{1,2}|[IVXL]{1,5})\s*[.:]", re.IGNORECASE)
AFTER_REFERENCES = "Tables and figures after the references"
REFERENCE_ENTRY = re.compile(r"^\s*\[[A-Za-z+]*\d{1,3}[a-z]?\]\s+\S")
APPENDIX = re.compile(r"^(appendix|appendices|supplementary|[A-Z]\.?\s+[A-Z])", re.IGNORECASE)

# TeX fonts store these pairs as one character. Superscripts are left alone.
LIGATURES = str.maketrans({
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st",
})


class Page(BaseModel):
    number: int
    text: str


class Section(BaseModel):
    title: str
    level: int
    page: int
    parts: list[Page] = []  # the section's text, split by page
    is_references: bool = False


class ParsedPaper(BaseModel):
    title: str
    pages: list[Page]
    sections: list[Section]
    tables: list[Table] = []


class _Line(BaseModel):
    text: str
    size: float
    bold: bool
    page: int
    block: int
    lines_in_block: int


def _read_lines(document: pymupdf.Document) -> tuple[list[_Line], list[Page], list[Table]]:
    lines: list[_Line] = []
    tables = []
    pages: list[Page] = []
    block_id = 0
    for index, page in enumerate(document):
        number = index + 1
        page_text: list[str] = []
        pieces: list[Piece] = []
        content = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
        for block in content["blocks"]:
            block_id += 1
            block_lines = []
            for raw in block.get("lines", []):
                # Rotated text is almost always a margin stamp, such as arXiv's.
                if abs(raw["dir"][1]) > 0.1:
                    continue
                spans = [span for span in raw["spans"] if span["text"].strip()]
                text = join_spans(raw["spans"], keep_marks=True).translate(LIGATURES)
                if not spans or not text:
                    continue
                longest = max(spans, key=lambda span: len(span["text"]))
                bold = all(span["flags"] & 16 or "bold" in span["font"].lower() for span in spans)
                block_lines.append((raw["bbox"], text, longest["size"], bold))
                if cell := join_spans(raw["spans"], keep_marks=False).translate(LIGATURES):
                    pieces.append(Piece(*raw["bbox"], cell, bold, block_id))
            merged = _merge_same_row(block_lines)
            for text, size, bold in merged:
                lines.append(
                    _Line(text=text, size=round(size, 1), bold=bold, page=number,
                          block=block_id, lines_in_block=len(merged))
                )
                page_text.append(text)
            if merged:
                page_text.append("")
        pages.append(Page(number=number, text="\n".join(page_text).strip()))
        tables += find_on_page(number, pieces, page.rect.width)
    return lines, pages, choose_tables(tables)


def _merge_same_row(rows: list[tuple]) -> list[tuple[str, float, bool]]:
    """Join pieces on the same row, such as "3.1" and "Method" split by a wide gap."""
    merged: list[list] = []
    for bbox, text, size, bold in rows:
        if merged:
            last = merged[-1]
            height = min(bbox[3] - bbox[1], last[0][3] - last[0][1])
            overlap = min(bbox[3], last[0][3]) - max(bbox[1], last[0][1])
            if height > 0 and overlap > 0.6 * height and bbox[0] >= last[0][2] - 1:
                last[1] = f"{last[1]} {text}"
                last[2] = max(last[2], size)
                last[3] = last[3] and bold
                last[0] = (last[0][0], min(last[0][1], bbox[1]), bbox[2], max(last[0][3], bbox[3]))
                continue
        merged.append([bbox, text, size, bold])
    return [(text, size, bold) for _, text, size, bold in merged]


def _body_size(lines: list[_Line]) -> float:
    sizes: Counter[float] = Counter()
    for line in lines:
        sizes[line.size] += len(line.text)
    return sizes.most_common(1)[0][0] if sizes else 10.0


def _heading(line: _Line, body: float, body_started: bool) -> tuple[str, int] | None:
    """Return (title, level) when a line looks like a section heading.

    `body_started` is False until the first clear heading. Before that, a line
    such as "R. Smith" or "V. Kumar" is an author, not section R or V.
    """
    text = line.text.strip()
    if not 3 <= len(text) <= 90 or line.lines_in_block > 3:
        return None
    match = NUMBER.match(text)
    name = text[match.end():].strip() if match else text
    plain = name.lower().rstrip(".: ")
    letters = [char for char in name if char.isalpha()]
    if len(letters) < 3:
        return None
    larger = line.size >= body + 0.8
    stands_out = larger or line.bold or (len(letters) > 4 and name.isupper())
    if plain in KNOWN_HEADINGS and (stands_out or line.lines_in_block == 1):
        level = match["arabic"].count(".") + 1 if match and match["arabic"] else 1
        return name.rstrip(".: "), level
    if not match or not stands_out:
        return None
    if not match["arabic"] and not body_started:
        return None
    # A numbered line that reads like a sentence or a table row is not a heading.
    if name[-1] in ".,;" or not name[0].isupper() or len(letters) / len(name) < 0.6:
        return None
    level = match["arabic"].count(".") + 1 if match["arabic"] else 1
    return name, level


def _repeated_lines(lines: list[_Line], page_count: int) -> set[str]:
    """Running headers and footers: the same line on many pages."""
    if page_count < 4:
        return set()
    seen: dict[str, set[int]] = {}
    for line in lines:
        seen.setdefault(line.text, set()).add(line.page)
    return {text for text, pages in seen.items() if len(pages) >= max(3, page_count * 0.4)}


def _title(lines: list[_Line], metadata_title: str, fallback: str) -> str:
    first = [line for line in lines if line.page == 1][:40]
    candidates = [line for line in first if len(line.text) > 3 and not line.text.lower().startswith("arxiv:")]
    if candidates:
        largest = max(line.size for line in candidates)
        if largest >= _body_size(lines) + 1:
            start = next(i for i, line in enumerate(candidates) if line.size == largest)
            parts = []
            for line in candidates[start:start + 5]:
                if abs(line.size - largest) > 0.3:
                    break
                parts.append(line.text)
            title = " ".join(parts).strip()
            if 8 <= len(title) <= 300:
                return title
    metadata_title = " ".join((metadata_title or "").split())
    if len(metadata_title) >= 8 and not metadata_title.lower().startswith(("microsoft word", "untitled")):
        return metadata_title
    return fallback


def parse_pdf(path: Path, fallback_title: str) -> ParsedPaper:
    with MUPDF_LOCK, pymupdf.open(path, filetype="pdf") as document:
        lines, pages, tables = _read_lines(document)
        metadata_title = (document.metadata or {}).get("title") or ""

    body = _body_size(lines)
    skip = _repeated_lines(lines, len(pages))
    title = _title(lines, metadata_title, fallback_title)

    sections: list[Section] = []
    current = Section(title="Front matter", level=1, page=1)
    in_references = False

    # A table of contents repeats every heading with a page number after it.
    names = {found[0] for line in lines if (found := _heading(line, body, body_started=True))}

    for line in lines:
        if line.text in skip:
            continue
        found = _heading(line, body, body_started=current.title != "Front matter")
        if found and TRAILING_PAGE.search(found[0]) and TRAILING_PAGE.sub("", found[0]) in names:
            found = None
        # Inside the reference list, only an appendix heading ends the list.
        if found and in_references and not APPENDIX.match(line.text):
            found = None
        if not found and in_references and FLOAT_CAPTION.match(line.text):
            found = (AFTER_REFERENCES, 1)
        elif not found and current.title == AFTER_REFERENCES and REFERENCE_ENTRY.match(line.text):
            sections.append(current)
            in_references = True
            current = Section(title="References", level=1, page=line.page, is_references=True)
        if found:
            sections.append(current)
            name, level = found
            in_references = name.lower() in REFERENCES
            current = Section(title=name, level=level, page=line.page, is_references=in_references)
        elif current.parts and current.parts[-1].number == line.page:
            current.parts[-1].text += f"\n{line.text}"
        else:
            current.parts.append(Page(number=line.page, text=line.text))
    sections.append(current)
    if not sections[0].parts:
        sections.pop(0)
    return ParsedPaper(title=title, pages=pages, sections=sections, tables=tables)
