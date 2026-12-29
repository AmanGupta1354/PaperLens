"""Matches citations to the reference list. Plain code only."""

import re
from dataclasses import dataclass

from ...papers.parser import ParsedPaper
from . import CheckResult, Finding
from .sentences import Sentence, join_lines, split_sentences

YEAR = re.compile(r"\b(?:19|20)\d{2}[a-z]?\b")
NUMBERED = re.compile(r"\[(\d{1,3}(?:\s*[,;\u2013-]\s*\d{1,3})*)\]")
KEYED = re.compile(r"\[([A-Z][A-Za-z+]{0,6}\d{2}[a-z]?(?:\s*[,;]\s*[A-Z][A-Za-z+]{0,6}\d{2}[a-z]?)*)\]")
ENTRY = re.compile(r"^\s*(?:\[(\d{1,3})\]|(\d{1,3})\.(?=\s+\D)|\[([A-Z][A-Za-z+]{0,6}\d{2}[a-z]?)\])\s*")
SURNAME = r"[A-Z][^\W\d_]+(?:[-'\u2019][A-Z]?[^\W\d_]+)*"
AUTHOR_YEAR = re.compile(
    rf"({SURNAME})(?:\s+et\s+al\.?|(?:,\s+{SURNAME})*,?\s+(?:and|&)\s+{SURNAME})?,?\s+\(?((?:19|20)\d{{2}}[a-z]?)\)?"
)
BROKEN = re.compile(r"\[\?+\]|\(\?+\)|\b(?:Table|Figure|Fig\.|Section|Sec\.|Equation|Eq\.)\s*\?\?|Error! Reference source not found")
MAX_LISTED = 8


@dataclass
class Entry:
    key: str
    page: int
    text: str
    # The part on the page where the entry starts. A quote has to be found on one page.
    start: str


def read_entries(paper: ParsedPaper) -> list[Entry]:
    """Read "[1] ...", "1. ..." or "[Bla93] ..." entries."""
    entries: list[Entry] = []
    for section in paper.sections:
        if not section.is_references:
            continue
        for part in section.parts:
            for line in part.text.splitlines():
                match = ENTRY.match(line)
                key = match and (match[1] or match[2] or match[3])
                # Entries count upwards, so "12. Springer" inside entry 3 isn't entry 12.
                if key and key.isdigit() and entries and int(key) != int(entries[-1].key if entries[-1].key.isdigit() else 0) + 1:
                    key = None
                if key:
                    entries.append(Entry(key, part.number, line.strip(), line.strip()))
                elif entries and part.number - entries[-1].page <= 1 and len(entries[-1].text) < 600:
                    entries[-1].text += f"\n{line}"
                    if part.number == entries[-1].page:
                        entries[-1].start += f"\n{line}"
    return entries


def _expand(inside: str) -> list[int]:
    numbers: list[int] = []
    for piece in re.split(r"\s*[,;]\s*", inside):
        ends = [int(value) for value in re.split(r"\s*[\u2013-]\s*", piece)]
        numbers += range(ends[0], ends[-1] + 1) if len(ends) == 2 and ends[0] < ends[1] < ends[0] + 50 else ends
    return numbers


def _keys(inside: str, numeric: bool) -> list[str]:
    return [str(number) for number in _expand(inside)] if numeric else re.split(r"\s*[,;]\s*", inside)


def _listed(keys: list[str]) -> str:
    shown = ", ".join(f"[{key}]" for key in keys[:MAX_LISTED])
    return shown + (f" and {len(keys) - MAX_LISTED} more" if len(keys) > MAX_LISTED else "")


def _first_line(entry: Entry) -> str:
    """Enough of an entry to recognise it, from one page."""
    return " ".join(join_lines(entry.start).split()[:25])


def _finding(type_: str, severity: str, page: int, quote: str, problem: str, fix: str) -> Finding:
    return Finding(
        check="references", type=type_, severity=severity, page=page, quote=quote, problem=problem, fix=fix, certain=True
    )


def _titles_match(first: Entry, second: Entry) -> bool:
    words = [set(re.findall(r"[a-z]{4,}", join_lines(entry.text).lower())) for entry in (first, second)]
    smaller = min(map(len, words))
    return smaller >= 5 and len(words[0] & words[1]) >= 0.85 * max(map(len, words))


def _check_entries(entries: list[Entry]) -> list[Finding]:
    findings = []
    for index, entry in enumerate(entries):
        twin = next((other for other in entries[:index] if _titles_match(other, entry)), None)
        if twin:
            findings.append(_finding(
                "Duplicate reference", "low", entry.page, _first_line(entry),
                f"References [{twin.key}] and [{entry.key}] look like the same work.", "Keep one entry and update the citations.",
            ))
    undated = [entry for entry in entries if not YEAR.search(entry.text)]
    if undated and len(undated) < 0.5 * len(entries):
        one = len(undated) == 1
        findings.append(_finding(
            "Reference without a year", "low", undated[0].page, _first_line(undated[0]),
            f"{'Reference' if one else 'References'} {_listed([entry.key for entry in undated])} "
            f"{'has' if one else 'have'} no publication year.",
            "Add the year, so readers can find the source.",
        ))
    return findings


def _check_citations(entries: list[Entry], sentences: list[Sentence], body: str) -> tuple[list[Finding], int]:
    numeric = entries[0].key.isdigit()
    known = {entry.key for entry in entries}
    highest = max(int(key) for key in known) if numeric else 0
    pattern = NUMBERED if numeric else KEYED
    reported: set[str] = set()
    findings: list[Finding] = []
    for sentence in sentences:
        for match in pattern.finditer(sentence.text):
            keys = _keys(match[1], numeric)
            missing = [key for key in keys if key not in known and key not in reported]
            if not missing:
                continue
            # "[0, 255]" and "[128]" are ranges and sizes, not citations.
            if numeric and any(not 1 <= int(key) <= highest + 20 for key in keys):
                continue
            reported.update(missing)
            one = len(missing) == 1
            findings.append(_finding(
                "Citation without a reference", "high", sentence.page, sentence.text,
                f"The text cites {_listed(missing)}, but the reference list doesn't include {'it' if one else 'them'}.",
                f"Add the missing {'entry' if one else 'entries'}, or correct the citation.",
            ))
    # Citations in tables and captions count too, so this looks at all of the text.
    cited = {key for match in pattern.finditer(body) for key in _keys(match[1], numeric)} & known
    used = [entry for entry in entries if entry.key in cited]
    unused = [entry for entry in entries if entry.key not in cited]
    # When few entries seem to be cited, the paper uses a citation style this code can't read.
    if unused and len(used) >= 0.5 * len(entries):
        one = len(unused) == 1
        findings.append(_finding(
            "Reference never cited", "low", unused[0].page, _first_line(unused[0]),
            f"{'Reference' if one else 'References'} {_listed([entry.key for entry in unused])} "
            f"{'is' if one else 'are'} in the list but never cited in the text.",
            f"Cite {'it' if one else 'them'} where relevant, or remove {'it' if one else 'them'}.",
        ))
    return findings, len(cited)


def _check_author_year(list_text: str, sentences: list[Sentence]) -> tuple[list[Finding], int]:
    findings, seen = [], set()
    flat = join_lines(list_text)
    for sentence in sentences:
        for name, year in AUTHOR_YEAR.findall(sentence.text):
            if (name, year) in seen or name.lower() in ("in", "since", "until", "from", "by", "of", "during", "table", "figure"):
                continue
            seen.add((name, year))
            places = [match.start() for match in re.finditer(re.escape(name), flat)]
            if any(year in flat[max(0, place - 60):place + 500] for place in places):
                continue
            # A name that is nowhere in the list may be a month, a city or a product: "Windows 2000".
            if not places and "et al" not in sentence.text and f"{name}, {year}" not in sentence.text:
                continue
            findings.append(_finding(
                "Citation without a reference", "high", sentence.page, sentence.text,
                f"The text cites {name} ({year}), but the reference list has no matching entry.",
                "Add the missing entry, or correct the name or year.",
            ))
    return findings, len(seen)


def check_references(paper: ParsedPaper) -> CheckResult:
    sentences = split_sentences(paper)
    findings = [
        _finding("Broken cross-reference", "high", sentence.page, sentence.text,
                 "This line has a placeholder where a citation, table or figure number should be.",
                 "Fix the label in your source file and rebuild the PDF.")
        for sentence in sentences if BROKEN.search(sentence.text)
    ]
    list_text = "\n".join(part.text for section in paper.sections if section.is_references for part in section.parts)
    if not list_text:
        return CheckResult(findings=findings, note="No reference list to check")
    entries = read_entries(paper)
    if len(entries) >= 2:
        body = "\n".join(
            join_lines(part.text) for section in paper.sections if not section.is_references for part in section.parts
        )
        more, cited = _check_citations(entries, sentences, body)
        findings += more + _check_entries(entries)
        note = f"{cited} of {len(entries)} references are cited"
    else:
        more, cited = _check_author_year(list_text, sentences)
        findings += more
        note = f"{cited} cited sources looked up"
    return CheckResult(findings=findings, note=note)
