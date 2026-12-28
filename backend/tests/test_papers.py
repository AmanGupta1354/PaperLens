"""PDF checks and parsing."""

import pytest

from app.papers.intake import PdfRejected, check_pdf
from app.papers.parser import LIGATURES, parse_pdf
from tests.sample_paper import RUNNING_HEADER, TITLE, build_blank_pages, build_paper, build_scan


def rejection(path, max_pages=60) -> str:
    with pytest.raises(PdfRejected) as caught:
        check_pdf(path, max_pages)
    return caught.value.code


def test_accepts_a_normal_paper(sample_pdf):
    assert check_pdf(sample_pdf, 60) >= 2


def test_rejects_other_files_even_when_named_pdf(tmp_path):
    fake = tmp_path / "paper.pdf"
    fake.write_bytes(b"MZ this is a program, not a paper" * 50)
    assert rejection(fake) == "not_pdf"


def test_rejects_a_damaged_pdf(tmp_path):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.7\n" + b"garbage " * 200)
    assert rejection(broken) == "damaged"


def test_rejects_a_locked_pdf(tmp_path):
    assert rejection(build_blank_pages(tmp_path / "locked.pdf", 1, password="secret")) == "locked"


def test_page_limit(tmp_path):
    path = build_blank_pages(tmp_path / "long.pdf", 5)
    assert check_pdf(path, 5) == 5
    assert rejection(path, max_pages=4) == "too_many_pages"


def test_rejects_a_scan(tmp_path):
    assert rejection(build_scan(tmp_path / "scan.pdf")) == "scanned"


def test_finds_title_and_sections(sample_pdf):
    paper = parse_pdf(sample_pdf, "fallback")
    assert paper.title == TITLE
    assert [section.title for section in paper.sections] == [
        "Front matter", "Abstract", "Introduction", "Related Work", "Method", "Training",
        "Dataset", "Results", "Limitations", "Conclusion", "References",
    ]
    assert next(s for s in paper.sections if s.title == "Training").level == 2


def test_only_the_reference_list_is_marked_as_references(sample_pdf):
    paper = parse_pdf(sample_pdf, "fallback")
    assert [s.title for s in paper.sections if s.is_references] == ["References"]
    assert "River graphs" in paper.sections[-1].parts[-1].text


def test_columns_are_read_in_order(sample_pdf):
    paper = parse_pdf(sample_pdf, "fallback")
    text = "\n".join(page.text for page in paper.pages)
    order = ["City drainage", "Street flooding damages", "Physical models", "GaugeNet represents",
             "We minimise", "We use 1,240", "Table 1 compares", "We did not test", "Street shape can"]
    positions = [text.index(phrase) for phrase in order]
    assert positions == sorted(positions)


def test_section_parts_carry_the_right_page(sample_pdf):
    paper = parse_pdf(sample_pdf, "fallback")
    pages = {page.number: page.text for page in paper.pages}
    for section in paper.sections:
        for part in section.parts:
            for line in part.text.splitlines():
                assert line in pages[part.number]


def test_running_headers_are_left_out_of_sections(tmp_path):
    paper = parse_pdf(build_paper(tmp_path / "long.pdf", repeat_body=4), "fallback")
    assert len(paper.pages) >= 4
    assert not any(RUNNING_HEADER in part.text for s in paper.sections for part in s.parts)


def test_roman_and_letter_headings(tmp_path):
    """IEEE style: "I. INTRODUCTION", then "A. Something" inside a section."""
    filler = "This sentence only fills the section with ordinary text. " * 3
    content = [("I. INTRODUCTION", filler), ("II. SENSOR LAYOUT", filler), ("A. Choosing Streets", filler), ("REFERENCES", "[1] A. Marsh. Paper. 2009.")]
    paper = parse_pdf(build_paper(tmp_path / "ieee.pdf", content=content), "fallback")
    assert [s.title for s in paper.sections] == ["Front matter", "INTRODUCTION", "SENSOR LAYOUT", "Choosing Streets", "REFERENCES"]
    assert paper.sections[-1].is_references


def test_table_of_contents_is_not_read_as_sections(tmp_path):
    filler = "This sentence only fills the section with ordinary text. " * 3
    content = [("Abstract", filler), ("1 Rain Gauges 2", ""), ("2 Experiment 2 3", ""),
               ("1 Rain Gauges", filler), ("2 Experiment 2", filler)]
    paper = parse_pdf(build_paper(tmp_path / "toc.pdf", content=content), "fallback")
    assert [s.title for s in paper.sections] == ["Front matter", "Abstract", "Rain Gauges", "Experiment 2"]


def test_ligatures_become_normal_letters():
    assert "e\ufb03cient \ufb01nal x\u00b2".translate(LIGATURES) == "efficient final x\u00b2"
