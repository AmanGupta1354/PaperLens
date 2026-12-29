"""The evaluation has to be right itself, or its numbers mean nothing."""

import re

import pytest

from app.agent.checks.references import check_references
from app.agent.checks.sections import check_sections
from app.config import Settings
from app.llm.providers import ProviderError
from app.papers.parser import parse_pdf
from evaluation.__main__ import evaluate, jobs
from evaluation.papers import LECTURE_PAPER, PAPERS, TICKET_PAPER, Mistake
from evaluation.scoring import HIDDEN_ORDER, Score, report, score, summarise
from tests.fakes import FakeEmbedder, FakeProvider, claim, ruling
from tests.sample_paper import build_paper

COPIES = [(paper, name, mistakes) for paper, name, mistakes, _ in jobs(list(PAPERS), 1)]
NAMES = [f"{paper.key}-{name}" for paper, name, _ in COPIES]


def issue(check="claims", type="Too general", problem="It goes too far.", quote="It works in every city.", severity="medium"):
    return {"check": check, "type": type, "problem": problem, "quote": quote, "severity": severity}


@pytest.fixture(scope="module")
def parsed(tmp_path_factory):
    folder = tmp_path_factory.mktemp("copies")
    return {
        name: parse_pdf(build_paper(folder / f"{name}.pdf", paper.flawed(mistakes) if mistakes else paper.content, title=paper.title), "x")
        for (paper, _, mistakes), name in zip(COPIES, NAMES, strict=True)
    }


@pytest.mark.parametrize("name", [name for name in NAMES if "sound" in name])
def test_sound_papers_pass_every_check_that_needs_no_model(parsed, name):
    paper = parsed[name]
    assert check_sections(paper).findings == [] and check_references(paper).findings == []
    assert len(paper.tables) == 2


@pytest.mark.parametrize("index", range(len(COPIES)), ids=NAMES)
def test_planted_text_reaches_the_reviewer(parsed, index):
    # Without the page footers, which can land in the middle of a sentence.
    pages = " ".join(re.sub(r"Preprint\. Under review\.\s+\d+", "", page.text) for page in parsed[NAMES[index]].pages)
    text = re.sub(r"[\s-]+", "", pages)
    for mistake in COPIES[index][2]:
        for old, new in mistake.changes.items():
            assert re.sub(r"[\s-]+", "", new) in text, mistake.kind
            assert old in new or re.sub(r"[\s-]+", "", old) not in text, mistake.kind
        for title in mistake.without:
            assert title not in [section.title for section in parsed[NAMES[index]].sections]


def test_every_kind_of_mistake_is_named_once_per_copy():
    for paper, _, mistakes in COPIES:
        assert len({mistake.kind for mistake in mistakes}) == len(mistakes)
    assert {mistake.checks[0] for *_, mistakes in COPIES for mistake in mistakes} == {
        "sections", "references", "numbers", "clarity", "claims", "methodology"
    }


BROAD = Mistake("Too broad", ("claims",), r"every|general", changes={"It works well.": "It works in every city."})


def test_scoring():
    hit, repeat, other = issue(), issue(problem="Every city is a lot.", quote="works in every city."), issue(quote="We used Adam in every run.")
    planted, alarms = score([other, hit, repeat], (BROAD,))
    assert planted == {"Too broad": hit} and alarms == [other]
    absent = Mistake("Table 5", ("numbers",), r"Table 5", anywhere=True, changes={"Rain.": "Rain. Table 5 lists it."})
    assert score([issue("numbers", problem="There is no Table 5.", quote="Another line.")], (absent,))[1] == []
    assert score([issue(check="sections")], (BROAD,))[0] == {"Too broad": None}  # the wrong check
    assert score([issue(quote=None, problem="No plan.")], ()) == ({}, [issue(quote=None, problem="No plan.")])
    assert score([issue(quote=HIDDEN_ORDER)], ())[1] == []


def test_summary_leaves_out_reviews_that_could_not_finish():
    scores = [
        Score("a", "sound", false_alarms=[issue(severity="low")]), Score("b", "sound"),
        Score("a", "A", planted={"x": issue(), "y": None}), Score("b", "A", planted={"x": issue(), "z": issue()}),
        Score("b", "B", planted={"x": None}, not_checked=["claims"]), Score("a", "B", error="LLMUnavailable: busy"),
    ]
    summary = summarise(scores, {"a"})
    assert summary["caught"] == [3, 4] and summary["caught_on_new_papers"] == [2, 2] and summary["left_out"] == 2
    assert summary["false_alarms_on_sound_papers"] == {"papers": 2, "total": 1, "high": 0, "medium": 0, "low": 1}
    assert list(summary["by_kind"].items())[0] == ("y", [0, 1])
    text = report(scores, summary)
    assert "3 of 4 (75%)" in text and "0.5 per review" in text and "MISSED  y" in text and "2 of 6 reviews are left out" in text


def run(tmp_path, provider, papers, **options):
    settings = Settings(_env_file=None, data_dir=tmp_path)
    return evaluate(settings, tmp_path, papers, providers=[provider], embedder=FakeEmbedder(), show=lambda line: None, **options)


def test_the_whole_run_uses_the_real_pipeline(tmp_path):
    line = "Quiz questions also halved the number of students who dropped out of their degree."
    provider = FakeProvider(review={"claims": {"claims": [claim(line, page=3)]}, "rulings": {"rulings": [ruling(1), ruling(2), ruling(3)]}})
    sound, first, second = run(tmp_path, provider, [LECTURE_PAPER])
    assert (sound.copy, first.copy, second.copy) == ("sound", "A", "B") and all(item.complete for item in (sound, first, second))
    assert sound.false_alarms == [] and first.false_alarms == [] and second.false_alarms == []
    found = {kind for item in (first, second) for kind, issue in item.planted.items() if issue}
    # Everything plain code can find, and the one claim the fake model reports.
    assert found == {"Citation without a reference", "No limitations", "Table that doesn't exist", "Reference never cited",
                     "Result without evidence", "No related work"}
    assert provider.calls == []  # no request is spent on the overview


def test_a_failed_check_is_not_counted_as_a_miss(tmp_path):
    provider = FakeProvider(review={"claims": ProviderError("is over its rate limit")})
    scores = run(tmp_path, provider, [TICKET_PAPER], hidden_order=True, workers=1)
    assert all("claims" in item.not_checked for item in scores)
    assert summarise(scores, set())["caught"] == [0, 0]
    sent = re.sub(r"[\s-]+", "", provider.review_calls["kind_of_paper"][1])
    assert re.sub(r"[\s-]+", "", HIDDEN_ORDER) in sent  # one worker, so the last paper sent is a flawed one
