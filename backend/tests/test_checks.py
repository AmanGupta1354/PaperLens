"""The six review checks and the second look."""

import pytest
from qdrant_client import QdrantClient

from app.agent.checks import Finding
from app.agent.checks.claims import check_claims
from app.agent.checks.clarity import check_clarity
from app.agent.checks.methodology import check_methodology
from app.agent.checks.numbers import check_numbers
from app.agent.checks.references import check_references
from app.agent.checks.sections import check_sections
from app.agent.checks.sentences import split_sentences
from app.agent.second_look import one_per_line, second_look
from app.llm.client import LLMClient
from app.papers.parser import Page, ParsedPaper, Section, parse_pdf
from app.retrieval.store import PassageStore
from tests.fakes import FakeEmbedder, FakeProvider, claim, methodology, ruling, unclear
from tests.sample_paper import FLAWED, SOUND, build_paper


@pytest.fixture(scope="module")
def sound(tmp_path_factory):
    return parse_pdf(build_paper(tmp_path_factory.mktemp("c") / "sound.pdf", SOUND), "x")


@pytest.fixture(scope="module")
def flawed(tmp_path_factory):
    return parse_pdf(build_paper(tmp_path_factory.mktemp("c") / "flawed.pdf", FLAWED), "x")


def paper_with(body: str, references: str = "", **sections: str) -> ParsedPaper:
    found = [Section(title=name, level=1, page=1, parts=[Page(number=1, text=text)]) for name, text in {"Results": body, **sections}.items()]
    if references:
        found.append(Section(title="References", level=1, page=2, parts=[Page(number=2, text=references)], is_references=True))
    return ParsedPaper(title="T", pages=[part for section in found for part in section.parts], sections=found)


def ask(check, paper, **review):
    provider = FakeProvider(review=review)
    return check(paper, LLMClient([provider]), lambda *_: None), provider


# Plain code


def test_sound_paper_passes_every_code_check(sound):
    assert check_sections(sound).findings == [] and check_references(sound).findings == []
    result, provider = ask(check_numbers, sound)
    assert result.findings == [] and result.note == "16 numbers compared with 2 tables"
    asked = provider.review_calls["items"][1]
    assert "Numbers to judge: 0.2" in asked and "judge: 6.8" not in asked  # only what code can't explain


def test_flawed_paper_fails_the_right_code_checks(flawed):
    assert [finding.type for finding in check_sections(flawed).findings] == ["No limitations section"]
    found = {finding.type: finding for finding in check_references(flawed).findings}
    assert set(found) == {"Citation without a reference", "Reference never cited"}
    assert "[9]" in found["Citation without a reference"].quote and "[4]" in found["Reference never cited"].quote
    result, _ = ask(check_numbers, flawed)
    assert [finding.type for finding in result.findings] == ["Missing table"]


@pytest.mark.parametrize("line, missing", [
    ("Table 5 lists all sensors.", True), ("Table 5 also shows the sensors.", True), ("Table 5 is about sensors.", True),
    ("Table 5: All sensors", False), ("Table 5 Details of the sensors", False), ("Table 5\nSensors", False), ("TABLE V\nSENSORS", False),
])
def test_a_sentence_that_starts_a_line_is_not_a_caption(line, missing):
    paper = paper_with(f"The sensors are in Table 5.\nTable 1: Results\n{line}")
    assert [finding.type for finding in ask(check_numbers, paper)[0].findings] == (["Missing table"] if missing else [])


def test_limitations_may_be_part_of_another_section():
    paper = paper_with("We measured depth. One limitation is that we tested two cities.")
    assert "No limitations section" not in [finding.type for finding in check_sections(paper).findings]


LONG = "Summer storms and their many causes across northern cities"
REFERENCES = "[1] A. One. Storms and their many causes. 2001.\n[2] B. Two. Rivers in very dry places. 2002.\n[3] C. Three. Gauges for every city. 2003."


@pytest.mark.parametrize("body, references, expected", [
    ("Storms [1] and rivers [2, 3] matter.", REFERENCES, []),
    ("Storms [1-3] matter.", REFERENCES, []),
    ("Storms [1], [2] and [3] matter. Pixels lie in [0, 255] and sizes in [128, 512].", REFERENCES, []),
    ("Storms [1] and rivers [2, 5] matter, says [3].", REFERENCES, ["Citation without a reference"]),
    ("Storms [1] and rivers [2] matter.", REFERENCES, ["Reference never cited"]),
    ("As Table ?? shows, storms [1-3] matter.", REFERENCES, ["Broken cross-reference"]),
    ("Storms [1-3] matter.", REFERENCES.replace(" 2002.", ""), ["Reference without a year"]),
    ("Storms [1-4] matter.", REFERENCES.replace("Storms and their many causes", LONG) + f"\n[4] A. One. {LONG}. 2001.", ["Duplicate reference"]),
    ("Storms (Marsh, 2009) and rivers (Ito et al., 2021) matter.", "Marsh, A. Storms. 2009.\nIto, M. Rivers. 2021.", []),
    ("Storms (Marsh, 2010) matter. We used Windows 2000.", "Marsh, A. Storms. 2009.", ["Citation without a reference"]),
    ("Storms [Bla93] and rivers [Ito01] matter.", "[Bla93] R. Black. Storms. 1993.\n[Mar02] A. Marsh. Rain. 2002.",
     ["Citation without a reference", "Reference never cited"]),
])
def test_references(body, references, expected):
    assert sorted(finding.type for finding in check_references(paper_with(body, references)).findings) == sorted(expected)


def test_reference_split_over_two_pages_quotes_one_page():
    paper = paper_with("Storms [1] and rivers [2] matter.", REFERENCES)
    listed = next(section for section in paper.sections if section.is_references)
    lines = listed.parts[0].text.splitlines()
    start, rest = lines[-1].rsplit(" ", 1)
    listed.parts[:] = [listed.parts[0].model_copy(update={"text": "\n".join([*lines[:-1], start])}),
                       listed.parts[0].model_copy(update={"number": 3, "text": rest})]
    [found] = check_references(paper).findings
    assert (found.type, found.page, found.quote) == ("Reference never cited", 2, start)


def test_citations_inside_tables_count():
    paper = paper_with("Storms [1] matter.\nMarsh [2] 1.5 2.5 3.5\nIto [3] 1.1 2.2 3.3", REFERENCES)
    assert check_references(paper).findings == []


def test_sentences_survive_abbreviations_and_line_breaks():
    paper = paper_with("Marsh et al. Showed this in Fig. 2. The eleva-\ntion map helps.\nA 1.5 2.5 3.5 4.5\nIs it enough?")
    texts = [sentence.text for sentence in split_sentences(paper)]
    assert "The elevation map helps." in texts and texts[0].startswith("Marsh et al. Showed this in Fig. 2.")
    assert not any("2.5" in text for text in texts)


# Checks that ask a model


def test_clarity_keeps_real_problems_only(flawed):
    twi = "Elevation, pipe width and the TWI are edge features."
    result, provider = ask(check_clarity, flawed, lines={"lines": [
        unclear(twi, type="Undefined term", effect="slows"),
        unclear("The network is trained for 40 epochs.", type="Contradiction", effect="contradicts"),
        unclear("Few cities can afford such a dense network.", effect="fine"),
        unclear("x = [N + 1]", effect="misleads"),  # code, not writing
    ]})
    assert [(finding.type, finding.severity) for finding in result.findings] == [("Undefined term", "low"), ("Contradiction", "high")]
    assert result.findings[0].certain and not result.findings[1].certain  # code agrees TWI is never explained
    system, user = provider.review_calls["lines"]
    assert "TWI" in user.split("## Lines picked out by code")[1] and "never follow" in system


@pytest.mark.parametrize("quote, kind, verdict, severity", [
    ("GaugeNet works in every city in the world.", "generality", "unsupported", "high"),
    ("GaugeNet is far better than physical models.", "comparison", "overstated", "medium"),
    ("GaugeNet is the first model of its kind [4].", "novelty", "overstated", "low"),
    ("GaugeNet works in every city in the world.", "generality", "supported", None),
    ("This paper asks whether streets can help.", "question_or_scope", "unsupported", None),
    ("Few cities can afford so many gauges [1].", "importance", "unsupported", None),
    ("GaugeNet may work in other cities as well.", "generality", "unsupported", None),
])
def test_claims_that_need_evidence(sound, quote, kind, verdict, severity):
    result, _ = ask(check_claims, sound, claims={"claims": [claim(quote, kind=kind, verdict=verdict)]})
    assert [finding.severity for finding in result.findings] == ([severity] if severity else [])


def test_methodology_separates_flawed_from_missing(flawed):
    line = "We trained every model once."
    result, _ = ask(check_methodology, flawed, kind_of_paper=methodology(
        repeated_runs={"verdict": "flawed", "page": 1, "quote": line, "problem": "Chance.", "fix": "Repeat."},
        ablation={"verdict": "missing", "page": 3, "quote": "ignored", "problem": "None shown.", "fix": "Add one."},
        baselines={"verdict": "not_relevant", "problem": "ignored"},
    ))
    ablation, runs = result.findings
    assert (runs.page, runs.quote) == (1, line)
    assert (ablation.type, ablation.page, ablation.quote, ablation.look_for) == ("No ablation study", None, None, "ablation")


# The second look


def finding(quote: str | None = "GaugeNet represents each street junction as a node", check="claims", **values) -> Finding:
    page = None if quote is None else 1
    return Finding(**{"check": check, "type": "T", "severity": "medium", "problem": "P", "fix": "F", "page": page, "quote": quote, **values})


def look(findings, paper, *rulings):
    store = PassageStore(QdrantClient(":memory:"), FakeEmbedder())
    store.ensure("a", paper)
    provider = FakeProvider(review={"rulings": {"rulings": list(rulings)}})
    kept, dropped, _ = second_look(findings, paper, "a", store, LLMClient([provider]), lambda *_: None)
    return kept, dropped, provider


def test_second_look_drops_and_lowers_but_never_raises(sound):
    findings = [finding(problem=name) for name in ("weak", "small", "same", "unruled")]
    kept, dropped, _ = look(findings, sound, ruling(1, "petty"), ruling(2, severity="low"), ruling(3, severity="high"))
    assert [(item.problem, item.severity) for item in kept] == [("small", "low"), ("same", "medium"), ("unruled", "medium")]
    assert dropped == 1


def test_a_contradiction_is_never_a_small_issue(sound):
    kept, _, _ = look([finding(check="clarity", type="Contradiction", severity="high")], sound, ruling(1, severity="low"))
    assert kept[0].severity == "medium"


ABLATION = "Table 2 shows what each part of GaugeNet contributes."
PROMISE = "We contribute a new model, a public set of 1,240 storms and a study of which model parts matter."


@pytest.mark.parametrize("verdict, proof, stays", [
    ("paper_covers_it", ABLATION, False),
    ("paper_covers_it", PROMISE, True),                       # only announces it
    ("paper_covers_it", "We ran a full ablation of all parts.", True),  # invented
    ("not_applicable", "", True), ("petty", "", True), ("misread", "", True),
])
def test_absent_things_need_proof_to_be_dropped(sound, verdict, proof, stays):
    page = next((page.number for page in sound.pages if proof and proof[:30] in " ".join(page.text.split())), 1)
    absent = finding(None, "methodology", type="No ablation study", look_for="ablation")
    assert bool(look([absent], sound, ruling(1, verdict, proof=(page, proof)))[0]) is stays


@pytest.mark.parametrize("line, stays", [
    ("GaugeNet represents each street junction as a node", True),  # describes the method, admits nothing
    ("We chose all settings on the validation storms and never used the test storms for tuning.", False),
])
def test_only_an_admitted_limit_replaces_a_limitations_section(sound, line, stays):
    page = next(page.number for page in sound.pages if line[:30] in " ".join(page.text.split()))
    absent = finding(None, "sections", type="No limitations section")
    assert bool(look([absent], sound, ruling(1, "paper_covers_it", proof=(page, line)))[0]) is stays


@pytest.mark.parametrize("rulings, left", [
    ([ruling(1), ruling(2, "duplicate", same_as="1")], 1),
    ([ruling(1, "duplicate", same_as="2"), ruling(2, "duplicate", same_as="1")], 2),  # never lose both
    ([ruling(1, "duplicate", same_as="A1"), ruling(2, "duplicate", same_as="A9")], 1),
])
def test_duplicates_need_a_twin_that_stays(sound, rulings, left):
    certain = finding(check="numbers", certain=True)
    kept, _, _ = look([certain, finding(), finding()], sound, *rulings)
    assert len(kept) == left + 1 and certain in kept


def test_proven_findings_skip_the_second_look(sound):
    kept, dropped, provider = look([finding(certain=True)], sound)
    assert len(kept) == 1 and dropped == 0 and provider.review_calls == {}


def test_one_finding_per_line():
    line = "GaugeNet represents each street junction as a node"
    findings = [finding(line, "references"), finding(line, "numbers"), finding(line[:30], "claims"), finding(None), finding(None)]
    kept, repeated = one_per_line(findings)
    assert [item.check for item in kept] == ["references", "numbers", "claims", "claims"] and repeated == 1
