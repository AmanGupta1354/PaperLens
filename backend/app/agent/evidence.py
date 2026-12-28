"""Quotes that back up a statement. Shared by every part that cites the paper."""

from pydantic import BaseModel

from .verify import find_quote

MAX_QUOTES = 3

QUOTE_RULES = """Copy each quote exactly, character for character, as one unbroken run of 8 to 40 words from a single page. Don't fix, shorten or join text, and don't use "...". Avoid quoting formulas or table rows.
- page: the number in the nearest "[page N]" mark above the quote. "## " lines and "[page N]" marks aren't part of the paper, so never quote them."""


class Evidence(BaseModel):
    page: int
    quote: str


def confirm_quotes(evidence: list[Evidence], pages: dict[int, str]) -> tuple[list[Evidence], int]:
    """Keep quotes that are on the page they cite, in the paper's own words.

    Returns (confirmed quotes, how many were dropped).
    """
    good: list[Evidence] = []
    dropped = 0
    for item in evidence:
        if len(good) == MAX_QUOTES:
            break
        words = find_quote(item.quote, pages.get(item.page, ""))
        if not words:
            dropped += 1
        elif all(words != other.quote for other in good):
            good.append(Evidence(page=item.page, quote=words))
    return good, dropped
