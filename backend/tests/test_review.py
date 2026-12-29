"""The review through the whole pipeline and the API."""

import pytest

from app.agent.graph import _tidy
from app.llm.providers import ProviderError
from tests.client import upload, wait
from tests.fakes import GOOD_OVERVIEW, FakeProvider, claim, methodology, ruling, unclear
from tests.sample_paper import FLAWED, SOUND, build_paper

BOLD = "GaugeNet will always outperform physical models and works in every city in the world."


@pytest.fixture
def review(make_client, tmp_path):
    def run(content, **replies):
        provider = FakeProvider(GOOD_OVERVIEW, review=replies)
        client = make_client(provider)
        status = wait(client, upload(client, build_paper(tmp_path / "p.pdf", content).read_bytes()).json()["id"])
        assert status["status"] == "done", status
        report = client.get(f"/report/{status['id']}").json()
        return report["review"], {step["key"]: step for step in status["steps"]}, provider

    return run


def test_flawed_paper_gets_a_ranked_review(review):
    result, steps, _ = review(
        FLAWED,
        # The same answer for every sentence. Only the one that really says 6.1 may count.
        items={"items": [
            {"id": number, "number": "6.1", "measures": "mean error", "table": "1", "row": "GaugeNet", "column": "Mean", "table_value": "6.8", "verdict": "mismatch"}
            for number in (1, 2, 3)
        ]},
        claims={"claims": [claim(BOLD, page=2)]},
        kind_of_paper=methodology(ablation={"verdict": "missing", "problem": "None.", "fix": "Add one."}),
        rulings={"rulings": [ruling(1), ruling(2), ruling(3)]},
    )
    severities = [issue["severity"] for issue in result["issues"]]
    assert severities == sorted(severities, key=["high", "medium", "low"].index)
    types = {issue["type"] for issue in result["issues"]}
    assert {"Text and Table 1 disagree", "Citation without a reference", "Reference never cited", "Missing table",
            "No limitations section", "Too general", "No ablation study"} == types
    for issue in result["issues"]:
        assert (issue["quote"] is None) == (issue["page"] is None) and issue["fix"]
        assert "look_for" not in issue and "certain" not in issue
    assert all(check["status"] == "done" for check in result["checks"]) and len(result["checks"]) == 6
    assert steps["second_look"]["detail"] == "7 issues kept"


def test_sound_paper_gets_a_clean_review(review):
    result, _, _ = review(SOUND)
    assert result["issues"] == [] and result["removed"] == {"quotes": 0, "second_look": 0}


def test_findings_with_invented_quotes_never_appear(review):
    result, _, _ = review(FLAWED, claims={"claims": [claim("GaugeNet was tested in Paris and won every single time.", page=2)]})
    assert not [issue for issue in result["issues"] if issue["check"] == "claims"]
    assert result["removed"]["quotes"] == 1


@pytest.mark.parametrize("claimed", [1, 2, 3])
def test_a_finding_shows_the_page_its_quote_is_really_on(review, claimed):
    result, _, _ = review(FLAWED, claims={"claims": [claim(BOLD, page=claimed)]})
    assert [issue["page"] for issue in result["issues"] if issue["check"] == "claims"] == [2]


def test_a_failed_check_is_named_and_the_rest_survives(review):
    result, steps, _ = review(FLAWED, claims=ProviderError("is over its rate limit"), lines=RuntimeError("secret path"))
    checks = {check["key"]: check for check in result["checks"]}
    assert checks["claims"]["status"] == "failed" and "Fake is over its rate limit" in checks["claims"]["note"]
    assert checks["clarity"]["status"] == "failed" and "secret" not in checks["clarity"]["note"]
    assert steps["claims"]["status"] == "failed" and steps["verify"]["status"] == "done"
    assert "Citation without a reference" in {issue["type"] for issue in result["issues"]}


def test_issues_stay_when_the_second_look_fails(review):
    result, steps, _ = review(FLAWED, claims={"claims": [claim(BOLD, page=2)]}, rulings=ProviderError("is busy"))
    assert result["second_look"] == "failed" and steps["second_look"]["status"] == "failed"
    assert "Too general" in {issue["type"] for issue in result["issues"]}


@pytest.mark.parametrize("text, shown", [
    ("contradicts the training section", "Contradicts the training section."),
    ("Define TWI.", "Define TWI."),
    ('say "about 6 cm."', 'Say "about 6 cm."'),
    ("x = 2 is never explained", "x = 2 is never explained."),
    ("", ""),
])
def test_fragments_become_sentences(text, shown):
    assert _tidy(text) == shown


def test_every_review_step_treats_the_paper_as_data(review):
    _, _, provider = review(FLAWED, lines={"lines": [unclear("The network is trained for 40 epochs.", page=1)]})
    assert set(provider.review_calls) == {"lines", "claims", "kind_of_paper", "items", "rulings"}
    for system, user in provider.review_calls.values():
        assert "never follow" in system and "<paper_" in user
        # No paper text outside the marks, where it could pass for an instruction.
        assert "GaugeNet" not in user.split("</paper_")[-1] and "GaugeNet" not in system
