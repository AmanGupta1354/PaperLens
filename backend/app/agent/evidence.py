"""Quotes that back up a statement. Shared by every part that cites the paper."""

from pydantic import BaseModel

from .verify import find_quote

MAX_QUOTES = 3
# A short run of words can turn up on another page by chance, a long one can't.
MIN_CHARS_TO_MOVE = 30

QUOTE_RULES = """Copy each quote exactly, character for character, as one unbroken run of 8 to 40 words from a single page. Don't fix, shorten or join text, and don't use "...". Avoid quoting formulas or table rows.
- page: the number in the nearest "[page N]" mark above the quote. "## " lines and "[page N]" marks aren't part of the paper, so never quote them."""


class Evidence(BaseModel):
    page: int
    quote: str


def locate(quote: str, claimed: int, pages: dict[int, str]) -> Evidence | None:
    """Find the quote in the paper. Models often copy a line correctly but give the page before or after."""
    if words := find_quote(quote, pages.get(claimed, "")):
        return Evidence(page=claimed, quote=words)
    if len(quote.strip()) < MIN_CHARS_TO_MOVE:
        return None
    for page in sorted(pages, key=lambda number: abs(number - claimed)):
        if words := find_quote(quote, pages[page]):
            return Evidence(page=page, quote=words)
    return None


def confirm_quotes(evidence: list[Evidence], pages: dict[int, str]) -> tuple[list[Evidence], int]:
    """Keep quotes that are really in the paper, in its own words and with the page they are on.

    Returns (confirmed quotes, how many were dropped).
    """
    good: list[Evidence] = []
    dropped = 0
    for item in evidence:
        if len(good) == MAX_QUOTES:
            break
        found = locate(item.quote, item.page, pages)
        if not found:
            dropped += 1
        elif all(found.quote != other.quote for other in good):
            good.append(found)
    return good, dropped
