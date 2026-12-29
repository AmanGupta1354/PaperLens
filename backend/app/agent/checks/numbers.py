"""Compares numbers in the text with the tables.

Plain code reads both and compares. Only numbers it can't match go to a model, which decides
whether they measure the same thing. Its answer is then checked against the table again.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from ...llm.client import LLMClient
from ...llm.prompting import wrap_paper
from ...llm.providers import Provider
from ...papers.parser import ParsedPaper
from ...papers.tables import Table, plain_label
from ..reading import CHARS_PER_TOKEN, PROMPT_TOKENS
from . import CheckResult, Finding
from .sentences import Sentence, split_sentences

VALUE = re.compile(
    r"(?<![\w.,/])(?<![A-Za-z]-)(?P<number>-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?!\w|[.,/]\d|-[A-Za-z])(?:\s*(?P<percent>%|percent\b))?"
)
LABELLED = re.compile(
    r"\b(?:tables?|tabs?\.|figures?|figs?\.?|sections?|secs?\.|equations?|eqs?\.?|appendix|algorithm|step|chapter|pages?|version|v\.|lemma|theorem)"
    r"\s*\(?\d+(?:\.\d+)*[a-z]?\)?(?:\s*(?:,|and|to|-|\u2013|&)\s*\d+(?:\.\d+)*[a-z]?)*",
    re.IGNORECASE,
)
CITATION = re.compile(r"\[[\d\s,;\u2013-]+\]|\((?:[^()]*\b(?:19|20)\d{2}[a-z]?)\)")
CITED_TABLE = re.compile(r"\b(?:tables?|tabs?\.)\s+(\d{1,2}|[IVXL]{1,5})\b(?:\s*(?:and|,|&|-|\u2013|to)\s*(\d{1,2}|[IVXL]{1,5})\b)?(?!\s+(?:of|in)\s+\[)", re.IGNORECASE)
# "by 4.4 cm" and "4.4 cm lower" describe a change. "reaches 4.4 cm" doesn't.
_ABOUT = r"(?:about|around|roughly|nearly|almost|over|only|up to|more than|less than|an? \w+)?"
CHANGE_BEFORE = re.compile(
    rf"\b(?:by|(?:gain|drop|difference|improvement|reduction|increase|decrease|speed-?up|factor|gap)\s+of)\s+{_ABOUT}\s*$", re.IGNORECASE
)
CHANGE_AFTER = re.compile(
    r"^\s*(?:%|percent)?\s*(?:-\s*)?(?:(?:percentage|[a-z]{1,3})\s+)?(?:points?|times|x|\u00d7|fold|faster|slower|lower|higher|better|worse|"
    r"more|less|fewer|shorter|longer|smaller|larger|improvement|reduction|increase|decrease|gain|drop)\b", re.IGNORECASE,
)
MAX_SENTENCES = 25


@dataclass(frozen=True)
class Value:
    shown: str
    amount: float
    decimals: int
    percent: bool

    def same_as(self, other: "Value") -> bool:
        """Equal after rounding to the less exact of the two, also across 0.914 and 91.4%."""
        for scale, shift in ((1, 0), (100, 2), (0.01, -2)):
            if scale != 1 and not (self.percent or other.percent):
                continue
            decimals = min(self.decimals, max(0, other.decimals - shift))
            if abs(self.amount - other.amount * scale) <= 0.5 * 10**-decimals + 1e-9:
                return True
        return False

    def rounding_slip(self, other: "Value") -> bool:
        """91.4 for 91.47: cut off instead of rounded, so it's untidy but hardly misleading."""
        return self.decimals != other.decimals and abs(self.amount - other.amount) < 10 ** -min(self.decimals, other.decimals)


def read_values(text: str) -> list[Value]:
    text = text.replace("\u2212", "-").replace("\u2013", " - ").replace("\u00b1", " ")
    # "1.7-2.0" is a range, not a negative number.
    text = re.sub(r"(?<=\d)-(?=\d)", " - ", text)
    values = []
    for match in VALUE.finditer(text):
        number = match["number"].replace(",", "")
        values.append(Value(
            match["number"] + ("%" if match["percent"] else ""), float(number),
            len(number.partition(".")[2]), bool(match["percent"]),
        ))
    return values


def text_values(sentence: str) -> list[Value]:
    """Numbers that report something, without years, citations and "Section 3"."""
    cleaned = LABELLED.sub(" ", CITATION.sub(" ", sentence))
    return [
        value for value in read_values(cleaned)
        if value.percent or value.decimals or not 1900 <= value.amount <= 2099
    ]


def _grid(table: Table) -> list[list[list[Value]]]:
    return [[read_values(cell) for cell in row] for row in table.rows]


def _is_change(value: Value, sentence: str) -> bool:
    for match in re.finditer(rf"(?<![\w.]){re.escape(value.shown.rstrip('%'))}(?![\w]|\.\d)", sentence):
        if CHANGE_BEFORE.search(sentence[: match.start()]) or CHANGE_AFTER.search(sentence[match.end():]):
            return True
    return False


def _calculated(value: Value, table: Table) -> bool:
    """True when the number is a difference, ratio or percentage change within one row or column."""
    grid = _grid(table)
    width = max(map(len, grid), default=0)
    lines = grid + [[row[column] for row in grid if len(row) > column] for column in range(width)]
    slack = 1.01 * 10**-value.decimals
    for line in lines:
        numbers = [number.amount for cell in line for number in cell[:1]]
        for first in numbers:
            for second in numbers:
                if first == second:
                    continue
                results = [abs(first - second)]
                if second:
                    results.append(abs(first - second) / abs(second) * 100 if value.percent else abs(first / second))
                if any(abs(abs(value.amount) - result) <= slack for result in results):
                    return True
    return False


@dataclass
class Suspect:
    sentence: Sentence
    values: list[Value]
    tables: list[Table]


def find_suspects(sentences: list[Sentence], tables: list[Table]) -> tuple[list[Suspect], int]:
    """Return sentences with numbers that no table explains, and how many numbers were compared."""
    by_label = {table.label: table for table in tables}
    in_tables = {table.label: [v for row in _grid(table) for cell in row for v in cell] for table in tables}
    suspects, compared = [], 0
    for sentence in sentences:
        labels = {plain_label(label) for match in CITED_TABLE.finditer(sentence.text) for label in match.groups() if label}
        cited = [by_label[label] for label in labels if label in by_label]
        candidates = cited or tables
        odd = []
        for value in text_values(sentence.text):
            # Whole numbers mean too many things ("8 layers") unless the sentence points at a table.
            if not (value.decimals or value.percent or (cited and value.amount > 10)):
                continue
            compared += 1
            if any(value.same_as(other) for table in candidates for other in in_tables[table.label]):
                continue
            if _is_change(value, sentence.text) and any(_calculated(value, table) for table in candidates):
                continue
            odd.append(value)
        if odd:
            suspects.append(Suspect(sentence, odd, candidates))
    # Sentences that name a table come first, because they are the ones most likely to matter.
    suspects.sort(key=lambda suspect: len(suspect.tables) == len(tables) and len(tables) > 1)
    return suspects[:MAX_SENTENCES], compared


# Small letters only, because "Table 5 Details of the runs" is a caption.
TELLS = (
    r"(?-i:shows?|lists?|gives?|presents?|reports?|compares?|summari[sz]es?|contains?|describes?|provides?|displays?|illustrates?|"
    r"demonstrates?|indicates?|reveals?|depicts?|details?|plots?|is|are|was|were|has|have|and)"
)


def _missing_tables(paper: ParsedPaper, sentences: list[Sentence]) -> list[Finding]:
    """Tables and figures the text mentions but the paper doesn't contain."""
    everything = "\n".join(page.text for page in paper.pages)
    findings = []
    for word, short in (("Table", r"(?:table|tab\.)"), ("Figure", r"(?:figure|fig\.)")):
        # A sentence can start a line too: "Table 5 lists the cities" isn't a caption.
        captions = {
            plain_label(label)
            for label in re.findall(rf"(?im)^\s*{short}\s*(\d{{1,2}}|[IVXL]{{1,5}})\b(?!\s+(?:also\s+)?{TELLS}\b)", everything)
        }
        if not captions:
            continue
        reported = set()
        for sentence in sentences:
            for match in re.finditer(rf"(?i)\b{short}\s*(\d{{1,2}})\b(?!\s+(?:of|in)\s+(?:\[|ref))(?!\.\d)", sentence.text):
                label = plain_label(match[1])
                if label in captions or label in reported:
                    continue
                reported.add(label)
                findings.append(Finding(
                    check="numbers", type=f"Missing {word.lower()}", severity="medium", certain=True,
                    page=sentence.page, quote=sentence.text,
                    problem=f"The text points to {word} {label}, but the paper has no {word} {label}.",
                    fix=f"Add {word} {label}, or correct the number.",
                ))
    return findings


class NumberVerdict(BaseModel):
    id: int
    number: str
    measures: str
    table: str
    # Naming the place first keeps the model from deciding by the value, which it knows is different.
    row: str
    column: str
    table_value: str
    verdict: Literal["mismatch", "calculated", "not_in_tables"]


class NumberAnswer(BaseModel):
    items: list[NumberVerdict] = Field(json_schema_extra={"minItems": 1})


SYSTEM = """You compare numbers in a research paper's text with the paper's own tables.

You get the tables, then sentences with numbers that don't appear in the tables. There are two possible reasons. Either the tables simply don't report that measurement, which is fine, or they do report it and the text states a different value, which is a mistake in the paper. Find out which, for every listed number:
- id: the sentence id. number: the listed number, copied exactly.
- measures: what the sentence says this number measures, in under 12 words: which method, metric, data and unit.
- table, row, column: where the tables report that same measurement: the table's number, such as "2", then the row label and the column label. Go by the method and the metric, and ignore the value, because it will be different. Captions often name the metric. Use "" for all three if no table reports this measurement.
- table_value: the value in that cell, copied exactly. Use "" if there is none.
- verdict:
  - mismatch: you named a cell for the same method, metric, data and unit, and its value is different.
  - calculated: the number comes from table values, such as a difference, ratio, percentage change or average.
  - not_in_tables: no table reports this measurement. Settings, dataset facts and results of other papers belong here.
A confidence level, an error bar, a p-value or a setting isn't the measurement itself, so it never mismatches a table of means. If you can't name the exact row and column, answer not_in_tables.

{data_rule}"""


def _prompt(suspects: list[Suspect], tables: list[Table], max_input_tokens: int) -> tuple[str, str]:
    room = int((max_input_tokens - PROMPT_TOKENS) * CHARS_PER_TOKEN)
    lines = [
        f"[{index}] (compare with {', '.join(f'Table {table.label}' for table in suspect.tables[:4])}) {suspect.sentence.text}\n"
        f"    Numbers to judge: {', '.join(value.shown for value in suspect.values)}"
        for index, suspect in enumerate(suspects, 1)
    ]
    sentences = "\n".join(lines)[: room // 2]
    share = max(300, (room - len(sentences)) // max(1, len(tables)))
    shown = "\n\n".join(f"{table.caption}\n{table.text()}"[:share] for table in tables)
    rule, wrapped = wrap_paper(f"## Tables\n{shown}\n\n## Sentences\n{sentences}")
    return SYSTEM.format(data_rule=rule), f"{wrapped}\n\nJudge every listed number."


def _confirm(answer: NumberAnswer, suspects: list[Suspect], tables: list[Table]) -> list[Finding]:
    """Keep a mismatch only if both numbers are really there and really differ."""
    by_label = {table.label: table for table in tables}
    findings, seen = [], set()
    for item in answer.items:
        if item.verdict != "mismatch" or not 1 <= item.id <= len(suspects):
            continue
        suspect = suspects[item.id - 1]
        value = next((v for v in suspect.values if v.shown.rstrip("%") == item.number.strip().rstrip("% ")), None)
        label = re.sub(r"(?i)^table\s*", "", item.table.strip())
        table = by_label.get(plain_label(label)) if re.fullmatch(r"\d{1,2}|[IVXL]+", label) else None
        shown = read_values(item.table_value)
        if not value or not table or not shown or (item.id, value.shown) in seen:
            continue
        cells = [v for row in _grid(table) for cell in row for v in cell]
        if shown[0].same_as(value) or not any(cell.amount == shown[0].amount for cell in cells):
            continue
        seen.add((item.id, value.shown))
        slip = shown[0].rounding_slip(value)
        findings.append(Finding(
            check="numbers", type="Rounding error" if slip else f"Text and Table {table.label} disagree",
            severity="low" if slip else "high",
            page=suspect.sentence.page, quote=suspect.sentence.text, certain=True,
            problem=f"The text says {value.shown} for {item.measures.strip().rstrip('.')}, but Table {table.label} shows {item.table_value.strip()}.",
            fix=f"Round the value in Table {table.label} correctly." if slip else "Find out which value is right, then use it in both places.",
        ))
    return findings


def check_numbers(paper: ParsedPaper, llm: LLMClient, on_provider: Callable[[Provider, str | None], None]) -> CheckResult:
    sentences = split_sentences(paper)
    findings = _missing_tables(paper, sentences)
    if not paper.tables:
        return CheckResult(findings=findings, note="No tables with numbers were found")
    suspects, compared = find_suspects(sentences, paper.tables)
    count = len(paper.tables)
    note = f"{compared} number{'' if compared == 1 else 's'} compared with {count} table{'' if count == 1 else 's'}"
    if not suspects:
        return CheckResult(findings=findings, note=note)
    answer, provider = llm.ask(NumberAnswer, lambda limit: _prompt(suspects, paper.tables, limit), on_provider)
    findings += _confirm(answer, suspects, paper.tables)
    return CheckResult(findings=findings, note=note, providers=[provider.label])
