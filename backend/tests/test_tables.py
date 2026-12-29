"""Reading tables and matching numbers against them."""

import pymupdf
import pytest

from app.agent.checks.numbers import NumberAnswer, _confirm, find_suspects, read_values, text_values
from app.agent.checks.sentences import Sentence, split_sentences
from app.papers.parser import parse_pdf
from app.papers.tables import Table, plain_label
from tests.sample_paper import FLAWED, SOUND, TABLE_1, build_paper


@pytest.fixture(scope="module")
def sound(tmp_path_factory):
    return parse_pdf(build_paper(tmp_path_factory.mktemp("t") / "sound.pdf", SOUND), "x")


@pytest.fixture(scope="module")
def flawed(tmp_path_factory):
    return parse_pdf(build_paper(tmp_path_factory.mktemp("t") / "flawed.pdf", FLAWED), "x")


def write_pdf(path, lines):
    """lines: (x, y, text, size)"""
    document = pymupdf.open()
    page = document.new_page()
    for x, y, text, size in lines:
        page.insert_text((x, y), text, fontsize=size)
    document.save(path)
    return path


def test_borderless_tables_are_read_cell_by_cell(sound):
    assert [table.label for table in sound.tables] == ["1", "2"]
    assert sound.tables[0].rows == TABLE_1[1:]


def test_captions_below_tables(tmp_path):
    rows = [(72, 100 + i * 14, f"Model {name}", 10) for i, name in enumerate("ABC")] + [
        (200, 100 + i * 14, value, 10) for i, value in enumerate(("1.5", "2.5", "3.5"))
    ]
    text = [(72, 60, "This opening paragraph has plenty of ordinary words and no numbers in it.", 10),
            (72, 146, "Table 1: Error of three models", 10),
            (72, 200, "Table 1 shows that the last of the three models has the highest error by far.", 10)]
    paper = parse_pdf(write_pdf(tmp_path / "below.pdf", rows + text), "x")
    assert len(paper.tables) == 1 and paper.tables[0].rows == [["Model A", "1.5"], ["Model B", "2.5"], ["Model C", "3.5"]]


def test_roman_table_numbers():
    assert [plain_label(label) for label in ("II", "IV", "ix", "03")] == ["2", "4", "9", "3"]


@pytest.mark.parametrize("text, expected", [
    ("cut error from 11.2 cm to 6.8 cm", ["11.2", "6.8"]),
    ("1.7-2.0 times faster", ["1.7", "2.0"]),
    ("fell by 12% in 2021 [14], see Table 3 and Section 4.2", ["12%"]),
    ("a 64-bit value in version 15.00.30729 of CRC-32", []),
    ("1,240 storms (Smith, 2019)", ["1,240"]),
])
def test_only_reported_values_are_compared(text, expected):
    assert [value.shown for value in text_values(text)] == expected


@pytest.mark.parametrize("a, b, same", [
    ("1.2", "1.16", True), ("91%", "0.914", True), ("6.1", "6.8", False), ("91.5", "91.47", True), ("91.4", "91.47", False), ("94.1", "91.4", False),
])
def test_rounding_is_not_a_mismatch(a, b, same):
    assert read_values(a)[0].same_as(read_values(b)[0]) is same


def suspects(text, table):
    return [value.shown for item in find_suspects([Sentence(text, 1, "Results")], [table])[0] for value in item.values]


@pytest.mark.parametrize("text, expected", [
    ("Table 1 shows an error of 6.8 cm.", []),
    ("The error falls by 4.4 cm.", []),               # 11.2 - 6.8, in one column
    ("The error is 39.3% lower.", []),                # (11.2 - 6.8) / 11.2
    ("The model is 1.6 times better.", []),           # 11.2 / 6.8
    ("The model reaches an error of 4.4 cm.", ["4.4"]),  # the same number, but not as a change
    ("The model reaches an error of 6.1 cm.", ["6.1"]),
])
def test_calculated_numbers_are_understood(text, expected):
    assert suspects(text, Table(label="1", page=1, caption="Table 1", rows=TABLE_1[1:])) == expected


def shown(found) -> set[str]:
    return {value.shown for item in found for value in item.values}


def test_only_unexplained_numbers_go_to_a_model(sound, flawed):
    # "Below 0.2 cm" is in no table. Code can't know why, so a model gets to judge it.
    assert shown(find_suspects(split_sentences(sound), sound.tables)[0]) == {"0.2"}
    found, compared = find_suspects(split_sentences(flawed), flawed.tables)
    assert shown(found) == {"0.001", "6.1"} and compared > 3


@pytest.mark.parametrize("table_value, kept", [("6.8", 1), ("5.5", 0), ("6.1", 0), ("", 0)])
def test_a_mismatch_needs_a_value_that_is_really_in_the_table(flawed, table_value, kept):
    found, _ = find_suspects(split_sentences(flawed), flawed.tables)
    number = next(index for index, item in enumerate(found, 1) if "6.1" in shown([item]))
    answer = NumberAnswer(items=[
        {"id": number, "number": "6.1", "measures": "mean error", "table": "Table 1", "row": "GaugeNet", "column": "Mean", "table_value": table_value, "verdict": "mismatch"}
    ])
    findings = _confirm(answer, found, flawed.tables)
    assert len(findings) == kept
    if kept:
        assert findings[0].problem == "The text says 6.1 for mean error, but Table 1 shows 6.8."
        assert findings[0].severity == "high"


def test_cutting_off_a_digit_is_only_a_small_issue():
    table = Table(label="1", page=1, caption="Table 1", rows=[["Model", "Accuracy"], ["Ours", "91.47"], ["Theirs", "88.20"]])
    found, _ = find_suspects([Sentence("Table 1 shows that ours reaches 91.4 accuracy.", 1, "Results")], [table])
    answer = NumberAnswer(items=[
        {"id": 1, "number": "91.4", "measures": "accuracy", "table": "1", "row": "Ours", "column": "Accuracy", "table_value": "91.47", "verdict": "mismatch"}
    ])
    assert [(item.type, item.severity) for item in _confirm(answer, found, [table])] == [("Rounding error", "low")]


def test_tables_behind_the_references_are_part_of_the_paper(tmp_path):
    lines = [(72, 72, "1 Results", 14)] + [(72, 100 + i * 12, "The results are given in the table at the end of this paper.", 10) for i in range(6)]
    lines += [(72, 200, "References", 14), (72, 220, "[1] A. Author. A first paper about storms. 2001.", 10),
              (72, 240, "Table 1: Error of two models", 10), (72, 256, "Model A", 10), (200, 256, "1.5", 10),
              (72, 268, "Model B", 10), (200, 268, "2.5", 10), (72, 300, "[2] B. Author. A second paper about storms. 2002.", 10)]
    paper = parse_pdf(write_pdf(tmp_path / "late.pdf", lines), "x")
    assert [(section.title, section.is_references) for section in paper.sections] == [
        ("Results", False), ("References", True), ("Tables and figures after the references", False), ("References", True)]
    assert len(paper.tables) == 1
