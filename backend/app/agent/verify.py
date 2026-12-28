"""Checks that a quoted line really exists on the page it cites."""

import re
import unicodedata

MIN_QUOTE_CHARS = 12

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-")
_MARKS = {ord("\u2018"): "'", ord("\u2019"): "'", ord("\u201c"): '"', ord("\u201d"): '"', ord("\u00ad"): None}
_LETTER = r"[^\W\d_]"


def _tidy(text: str) -> str:
    """Remove differences that come from fonts and layout, never from wording."""
    text = unicodedata.normalize("NFKC", text).translate(_DASHES).translate(_MARKS)
    # Join words split across lines. Number ranges such as "10-20" keep their dash.
    return re.sub(rf"(?<={_LETTER})-\s*\n\s*(?={_LETTER})", "", text)


def _pattern(wanted: str) -> str:
    """Match the characters in order, allowing any spacing between them."""
    parts = []
    for index, char in enumerate(wanted):
        between_letters = 0 < index < len(wanted) - 1 and wanted[index - 1].isalpha() and wanted[index + 1].isalpha()
        # A real hyphen at a line break ("state-of-the-\nart") is lost when lines are joined.
        parts.append("-?" if char == "-" and between_letters else re.escape(char))
    # The quote may not start or stop inside a word or number: "91.4" is not "91.47".
    before = r"(?<!\d)(?<!\d[.,])" if wanted[0].isdigit() else rf"(?<!{_LETTER})" if wanted[0].isalpha() else ""
    after = r"(?!\d|[.,]\d)" if wanted[-1].isdigit() else rf"(?!{_LETTER})" if wanted[-1].isalpha() else ""
    return before + r"\s*".join(parts) + after


def find_quote(quote: str, page_text: str) -> str | None:
    """Return the paper's own words for this quote, or None if they aren't on the page."""
    trimmed = quote.strip().strip("\"'\u201c\u201d\u2018\u2019").strip()
    trimmed = re.sub(r"^(\.\.\.|\u2026)|(\.\.\.|\u2026)$", "", trimmed)
    wanted = re.sub(r"\s+", "", _tidy(trimmed))
    page = _tidy(page_text)
    # Models often close a quote with a full stop the paper doesn't have there.
    for attempt in dict.fromkeys((wanted, wanted.rstrip(".,;:"))):
        if len(attempt) < MIN_QUOTE_CHARS:
            continue
        match = re.search(_pattern(attempt), page, re.IGNORECASE)
        if match:
            return " ".join(match.group().split())
    return None
