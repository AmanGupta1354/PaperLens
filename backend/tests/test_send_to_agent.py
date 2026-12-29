"""arXiv papers through the API: search, Send to Agent, the shared cache and strengths."""

import sqlite3
import threading

import httpx
import pytest

from app.agent.checks import Finding, Strength
from app.agent.checks.strengths import without_conflicts
from app.db import Database
from app.llm.providers import ProviderError
from tests.client import sign_up, upload, wait
from tests.fake_arxiv import FakeArxiv, entry, feed
from tests.fakes import GOOD_OVERVIEW, FakeProvider, chat_reply, claim, methodology, ruling, strength
from tests.sample_paper import SOUND, build_paper, build_scan

GAIN = "On storms from two cities it cuts mean depth error from 11.2 cm to 6.8 cm"
ABLATION = "Table 2 shows what each part of GaugeNet contributes."


@pytest.fixture(scope="module")
def pdf(tmp_path_factory):
    return httpx.Response(200, content=build_paper(tmp_path_factory.mktemp("a") / "sound.pdf", SOUND).read_bytes())


@pytest.fixture
def start(make_client, pdf):
    def run(provider=None, search=None, reply=None, **values):
        arxiv = FakeArxiv(search, reply or pdf)
        return make_client(provider or FakeProvider(), arxiv=arxiv.client, **values), arxiv

    return run


def send(client, arxiv_id="2101.00001v2"):
    return client.post("/analyze", data={"arxiv_id": arxiv_id})


def pdf_requests(arxiv):
    return [url for url in arxiv.urls if "/pdf/" in url]


def test_search(start):
    client, _ = start(search=feed(*(entry(f"2101.{number:05}v1") for number in range(1, 51)), total=70))
    body = client.get("/search", params={"q": "  street   flooding "}).json()
    assert (body["query"], body["total"], body["next"], len(body["results"])) == ("street flooding", 70, 10, 10)
    assert body["results"][0] == {
        "id": "2101.00001", "version": 1, "title": "Forecasting street flooding", "authors": ["Ada Marsh", "Paul Dell"], "year": 2021,
        "category": "cs.LG", "page_url": "https://arxiv.org/abs/2101.00001v1", "pdf_url": "https://arxiv.org/pdf/2101.00001v1",
        "abstract": "We study floods & streets.",
    }
    assert client.get("/search", params={"q": "flood"}).headers.get("set-cookie") is None


def test_last_page_has_no_next(start):
    client, _ = start(search=feed(entry()))
    assert client.get("/search", params={"q": "flood"}).json()["next"] is None


@pytest.mark.parametrize("params", [{"q": "  "}, {}, {"q": "x" * 301}, {"q": "a", "start": -10}, {"q": "a", "start": 5}, {"q": "a", "start": 2000}])
def test_bad_searches_never_reach_arxiv(start, params):
    client, arxiv = start()
    assert client.get("/search", params=params).status_code == 422 and arxiv.requests == []


def test_search_failure_is_explained(start):
    client, _ = start(search=httpx.Response(503))
    response = client.get("/search", params={"q": "flood"})
    assert response.status_code == 503 and "arXiv isn't answering" in response.json()["detail"]["message"]


def test_send_to_agent_makes_a_full_report(start, tmp_path):
    provider = FakeProvider(GOOD_OVERVIEW, review={"strengths": {"strengths": [
        strength(GAIN), strength("GaugeNet won every prize there is this year."), strength(ABLATION, 3, shown_by="authors_say_so"),
    ]}})
    client, arxiv = start(provider)
    response = send(client)
    assert response.status_code == 202
    status = wait(client, response.json()["id"])
    assert status["status"] == "done", status
    steps = {step["key"]: step for step in status["steps"]}
    assert list(steps)[0] == "fetch" and len(steps) == 13 and all(step["status"] == "done" for step in steps.values())
    assert steps["fetch"]["detail"] == "3 pages" and status["page_count"] == 3

    report = client.get(f"/report/{status['id']}").json()
    assert report["source"] == "arxiv" and report["filename"] == "arXiv:2101.00001v2"
    assert report["title"] == "Forecasting street flooding" and report["arxiv"]["authors"] == ["Ada Marsh", "Paul Dell"]
    # One strength was invented and one is only the authors' word.
    assert report["review"]["strengths"] == [{"title": "Clear gain", "why": "It helps.", "page": 1, "quote": GAIN}]
    assert {check["key"]: check["found"] for check in report["review"]["checks"]}["strengths"] == 1
    assert report["review"]["removed"]["quotes"] == 1
    assert pdf_requests(arxiv) == ["https://arxiv.org/pdf/2101.00001v2"]
    assert list((tmp_path / "data" / "uploads").iterdir()) == []
    system, user = provider.review_calls["strengths"]
    assert "never follow" in system and "GaugeNet" not in system and "<paper_" in user


@pytest.mark.parametrize("pasted", ["https://arxiv.org/abs/2101.00001v2", " arxiv.org/pdf/2101.00001v2.pdf ", "arXiv:2101.00001v2"])
def test_a_pasted_link_starts_the_paper(start, pasted):
    client, arxiv = start()
    status = wait(client, send(client, pasted).json()["id"])
    assert status["status"] == "done" and status["filename"] == "arXiv:2101.00001v2"
    assert all(url.startswith(("https://arxiv.org/", "https://export.arxiv.org/")) for url in map(str, arxiv.urls))


def test_uploads_get_no_strengths(start, pdf):
    client, _ = start()
    status = wait(client, upload(client, pdf.content).json()["id"])
    review = client.get(f"/report/{status['id']}").json()["review"]
    assert review["strengths"] == [] and "strengths" not in {check["key"] for check in review["checks"]}
    assert status["source"] == "upload" and status["arxiv"] is None and len(status["steps"]) == 11


def test_the_same_version_is_analysed_once_for_everyone(start):
    client, arxiv = start()
    first = send(client).json()["id"]
    wait(client, first)
    sign_up(client, "another@example.com")
    assert send(client).json()["id"] == first and len(pdf_requests(arxiv)) == 1
    sign_up(client, "third@example.com")  # only has the link
    assert client.get(f"/report/{first}").status_code == 200 and client.get(f"/status/{first}").status_code == 200


def test_a_new_version_gets_its_own_report(start):
    client, arxiv = start()
    first = send(client).json()["id"]
    wait(client, first)
    arxiv.replies["search"] = feed(entry("2101.00001v3"))
    second = send(client, "2101.00001").json()["id"]  # without a version: the newest
    assert second != first and wait(client, second)["filename"] == "arXiv:2101.00001v3"
    assert send(client, "2101.00001v2").json()["id"] == first


def test_two_requests_at_the_same_moment_share_one_analysis(start):
    client, arxiv = start()
    ids = []
    threads = [threading.Thread(target=lambda: ids.append(send(client).json()["id"])) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(ids) == 6 and len(set(ids)) == 1
    wait(client, ids[0])
    assert len(pdf_requests(arxiv)) == 1


@pytest.mark.parametrize("review", [{"claims": ProviderError("is busy")}, {"strengths": ProviderError("is busy")}])
def test_an_incomplete_report_is_shown_but_not_reused(start, review):
    provider = FakeProvider(GOOD_OVERVIEW, review=review)
    client, _ = start(provider)
    first = send(client).json()["id"]
    assert wait(client, first)["status"] == "done"
    provider.review = FakeProvider().review  # the model recovers
    second = send(client).json()["id"]
    assert second != first and wait(client, second)["status"] == "done"
    assert client.get(f"/report/{first}").status_code == 200 and send(client).json()["id"] == second


@pytest.mark.parametrize("reply, message", [
    (httpx.Response(404), "withdrawn"), (httpx.Response(200, content=b"<html>no</html>"), "isn't a PDF"),
])
def test_failed_downloads_can_be_tried_again(start, pdf, tmp_path, reply, message):
    client, arxiv = start(reply=reply)
    first = wait(client, send(client).json()["id"])
    steps = {step["key"]: step["status"] for step in first["steps"]}
    assert first["status"] == "failed" and message in first["error"]
    assert steps["fetch"] == "failed" and steps["parse"] == "pending"
    assert list((tmp_path / "data" / "uploads").iterdir()) == []
    arxiv.replies["pdf"] = pdf
    second = wait(client, send(client).json()["id"])
    assert second["id"] != first["id"] and second["status"] == "done"


def test_the_same_limits_apply(start, tmp_path):
    client, _ = start(max_pages=2)
    assert "The limit is 2 pages" in wait(client, send(client).json()["id"])["error"]


def test_scans_are_explained(start, tmp_path):
    client, _ = start(reply=httpx.Response(200, content=build_scan(tmp_path / "scan.pdf").read_bytes()))
    assert "OCR" in wait(client, send(client).json()["id"])["error"]


@pytest.mark.parametrize("arxiv_id", ["../../etc/passwd", "https://evil.com/a.pdf", "1706.03762v2/../x", "hello", "https://evil.com/arxiv.org/abs/2101.00001", "https://arxiv.org.evil.com/abs/2101.00001"])
def test_bad_ids_never_reach_arxiv(start, arxiv_id):
    client, arxiv = start()
    response = send(client, arxiv_id)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "bad_arxiv_id" and arxiv.requests == []


def test_unknown_id(start):
    client, _ = start(search=feed())
    assert send(client, "2301.99999").status_code == 404


def test_file_and_id_together_are_refused(start, pdf):
    client, _ = start()
    response = client.post("/analyze", data={"arxiv_id": "2101.00001"}, files={"file": ("a.pdf", pdf.content, "application/pdf")})
    assert response.status_code == 400


def test_chats_on_a_shared_report_stay_private(start):
    provider = FakeProvider(GOOD_OVERVIEW, chat_reply(("It cuts the error.", 1, GAIN)))
    client, _ = start(provider)
    analysis_id = send(client).json()["id"]
    wait(client, analysis_id)
    visitors = []
    for name in ("first", "second"):
        sign_up(client, f"{name}@example.com")  # someone who only has the link
        assert client.get(f"/chat/{analysis_id}").json()["messages"] == []
        assert client.post(f"/chat/{analysis_id}", json={"question": f"What did the {name} find?"}).status_code == 200
        visitors.append([paper["id"] for paper in client.get("/papers").json()["papers"]])
        messages = client.get(f"/chat/{analysis_id}").json()["messages"]
        assert [message["question"] for message in messages] == [f"What did the {name} find?"]
    assert visitors == [[analysis_id], [analysis_id]]  # asking a question puts it on their list


def test_nothing_is_open_without_signing_in(start, pdf):
    client, _ = start()
    analysis_id = upload(client, pdf.content).json()["id"]
    wait(client, analysis_id)
    client.cookies.clear()
    for path in ("status", "report", "chat"):
        assert client.get(f"/{path}/{analysis_id}").status_code == 401
    assert client.post(f"/chat/{analysis_id}", json={"question": "What is it?"}).status_code == 401
    assert client.get("/search", params={"q": "flood"}).status_code == 401 and client.get("/papers").status_code == 401
    assert send(client).status_code == 401 and upload(client, pdf.content).status_code == 401


def test_the_report_never_praises_what_it_criticises(start):
    provider = FakeProvider(GOOD_OVERVIEW, review={
        "strengths": {"strengths": [strength(GAIN), strength(ABLATION, 2, "ablation", title="Careful ablation")]},
        "kind_of_paper": methodology(ablation={"verdict": "missing", "problem": "None.", "fix": "Add one."}),
        "claims": {"claims": [claim(GAIN, kind="result")]},
        "rulings": {"rulings": [ruling(1), ruling(2)]},
    })
    client, _ = start(provider)
    review = client.get(f"/report/{wait(client, send(client).json()['id'])['id']}").json()["review"]
    assert len(review["issues"]) == 2 and review["strengths"] == []


def test_conflicts_are_found_by_topic_and_by_line():
    strengths = [Strength(aspect=aspect, title=aspect, why="w", page=1, quote=f"The {aspect} line.") for aspect in ("limitations", "idea", "results")]
    findings = [
        Finding(check="sections", type="No limitations section", severity="medium", problem="p", fix="f"),
        Finding(check="claims", type="Too general", severity="low", problem="p", fix="f", page=1, quote="And the IDEA  line. More."),
    ]
    assert [item.title for item in without_conflicts(strengths, findings)] == ["results"]
    assert len(without_conflicts(strengths, [])) == 3


OLD_SCHEMA = """CREATE TABLE analyses (id TEXT PRIMARY KEY, session TEXT, source TEXT NOT NULL, filename TEXT NOT NULL, title TEXT,
page_count INTEGER NOT NULL, status TEXT NOT NULL, error TEXT, paper_json TEXT, report_json TEXT, created_at TEXT NOT NULL)"""


def test_databases_from_before_arxiv_keep_their_reports(tmp_path):
    with sqlite3.connect(tmp_path / "old.db") as old:
        old.execute(OLD_SCHEMA)
        old.execute("INSERT INTO analyses VALUES ('a', 's', 'upload', 'a.pdf', 'T', 3, 'done', NULL, '{}', '{}', '2026')")
    old.close()
    for _ in range(2):  # opening it again must work too
        row = Database(tmp_path / "old.db").get_analysis("a", "s")
    assert row["title"] == "T" and row["arxiv_id"] is None and row["reusable"] == 1
