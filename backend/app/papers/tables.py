"""Finds tables by their captions and reads them row by row.

Tables in papers rarely have borders, so rows are found from where text sits on the page.
"""

import re
from dataclasses import dataclass

from pydantic import BaseModel

CAPTION = re.compile(r"^(?:table|tab\.)\s+(?P<label>\d{1,2}|[IVXL]{1,5})\b\s*(?P<mark>[.:|\u2013\u2014-]?)\s*(?P<rest>.*)$", re.IGNORECASE)
FIGURE = re.compile(r"^(?:figure|fig\.|algorithm|listing)\s+\d", re.IGNORECASE)
NUMBER = re.compile(r"\d")
# "5.1 Ablation Study" right after a table is the next heading, not a row holding 5.1.
HEADING = re.compile(r"^\d{1,2}(?:\.\d{1,2})*\.?\s+[A-Z][^\d]*$")
PROSE_WORDS = 8
MAX_ROWS = 60
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50}


class Table(BaseModel):
    label: str  # always an ordinary number, so "Table II" is "2"
    page: int
    caption: str
    rows: list[list[str]]

    def text(self) -> str:
        return "\n".join(" | ".join(row) for row in self.rows)


@dataclass
class Piece:
    """A run of text on one line, without footnote marks."""

    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    bold: bool
    block: int


def plain_label(label: str) -> str:
    """Read "II" as "2"."""
    if label.isdigit():
        return str(int(label))
    values = [_ROMAN[char] for char in label.upper()]
    pairs = zip(values, [*values[1:], 0], strict=True)
    return str(sum(-value if value < after else value for value, after in pairs))


def join_spans(spans: list[dict], keep_marks: bool) -> str:
    """Join the spans of a line, keeping raised footnote marks apart from numbers or leaving them out.

    A cell showing 2.08 with note 3 must never read as 2.083.
    """
    text = ""
    for span in spans:
        if span["flags"] & 1:  # raised
            if not keep_marks:
                continue
            if text[-1:].isdigit() and span["text"][:1].isdigit():
                text += " "
        text += span["text"]
    return " ".join(text.split())


def _rows(pieces: list[Piece]) -> list[list[Piece]]:
    """Group pieces that sit on the same line."""
    rows: list[list[Piece]] = []
    for piece in sorted(pieces, key=lambda p: ((p.y0 + p.y1) / 2, p.x0)):
        if rows:
            last = rows[-1][0]
            overlap = min(piece.y1, last.y1) - max(piece.y0, last.y0)
            if overlap > 0.5 * min(piece.y1 - piece.y0, last.y1 - last.y0):
                rows[-1].append(piece)
                continue
        rows.append([piece])
    return [sorted(row, key=lambda p: p.x0) for row in rows]


def _is_prose(row: list[Piece]) -> bool:
    words = " ".join(piece.text for piece in row).split()
    numbers = sum(bool(NUMBER.search(word)) for word in words)
    return len(row) <= 2 and len(words) >= PROSE_WORDS and numbers < 0.3 * len(words)


def _has_data(row: list[Piece]) -> bool:
    if len(row) == 1 and HEADING.match(row[0].text):
        return False
    return any(NUMBER.search(piece.text) for piece in row)


def _walk(rows: list[list[Piece]], start: float, down: bool) -> list[list[Piece]]:
    """Take rows from the caption outwards until the table ends."""
    ordered = [row for row in rows if (row[0].y0 >= start - 1 if down else row[0].y1 <= start + 1)]
    if not down:
        ordered.reverse()
    taken: list[list[Piece]] = []
    edge = start
    for row in ordered[:MAX_ROWS]:
        height = max(piece.y1 - piece.y0 for piece in row)
        gap = row[0].y0 - edge if down else edge - row[0].y1
        first = " ".join(piece.text for piece in row)
        if gap > (3.5 if not taken else 2.5) * height or _is_prose(row) or CAPTION.match(first) or FIGURE.match(first):
            break
        taken.append(row)
        edge = row[0].y1 if down else row[0].y0
    while taken and not _has_data(taken[-1]):
        taken.pop()
    return taken if down else taken[::-1]


def _number_rows(rows: list[list[Piece]]) -> int:
    return sum(sum(bool(NUMBER.search(piece.text)) for piece in row) >= 1 for row in rows)


@dataclass
class _Found:
    label: str
    page: int
    caption: str
    below: list[list[Piece]]
    above: list[list[Piece]]


def find_on_page(number: int, pieces: list[Piece], width: float) -> list[_Found]:
    found = []
    for index, piece in enumerate(pieces):
        match = CAPTION.match(piece.text)
        starts_block = index == 0 or pieces[index - 1].block != piece.block
        # "Table 1 compares ..." opens a sentence. A caption has a mark, bold type or nothing after its number.
        if not match or not (match["mark"] or piece.bold or (starts_block and not match["rest"])):
            continue
        block = [other for other in pieces if other.block == piece.block and other.y0 >= piece.y0 - 1]
        # In some PDFs the caption and the rows share a block, so only prose lines count as caption.
        caption = [piece]
        for other in block:
            if other is not piece and other.y0 > caption[-1].y0 and other.y0 - caption[-1].y1 < 4 and len(other.text.split()) >= 4 and not NUMBER.search(other.text):
                caption.append(other)
        left, right = min(p.x0 for p in caption), max(p.x1 for p in caption)
        middle, center = width / 2, (left + right) / 2
        in_column = right < middle + 12 or left > middle - 12
        if in_column and abs(center - middle) > 0.12 * width:
            nearby = [p for p in pieces if ((p.x0 + p.x1) / 2 < middle) == (center < middle)]
        else:
            nearby = pieces
        rows = _rows([p for p in nearby if p not in caption])
        found.append(_Found(
            plain_label(match["label"]), number, " ".join(p.text for p in caption),
            _walk(rows, caption[-1].y1, down=True), _walk(rows, piece.y0, down=False),
        ))
    return found


def choose_tables(found: list[_Found]) -> list[Table]:
    """Papers put all captions above their tables or all below, so the whole paper decides."""
    below = sum(_number_rows(item.below) >= 2 and _number_rows(item.above) < 2 for item in found)
    above = sum(_number_rows(item.above) >= 2 and _number_rows(item.below) < 2 for item in found)
    tables: dict[str, Table] = {}
    for item in found:
        first, second = (item.above, item.below) if above > below else (item.below, item.above)
        rows = first if _number_rows(first) >= 2 else second
        if _number_rows(rows) >= 2 and item.label not in tables:
            cells = [[piece.text for piece in row] for row in rows]
            tables[item.label] = Table(label=item.label, page=item.page, caption=item.caption, rows=cells)
    return list(tables.values())
