"""The arXiv client: ids, queries, turns, caching and downloads."""

import httpx
import pytest

from app.papers.arxiv import ArxivError, ArxivPaper, Turns, build_query, find_id, parse_id
from tests.fake_arxiv import Clock, FakeArxiv, entry, feed

PAPER = ArxivPaper(id="2101.00001", version=2, title="T", authors=["A"], abstract="", year=2021, category="cs.LG")


@pytest.mark.parametrize("text, expected", [
    ("1706.03762", ("1706.03762", None)), ("1706.03762v7", ("1706.03762", 7)), ("0704.0001", ("0704.0001", None)),
    ("hep-ex/0307015v1", ("hep-ex/0307015", 1)), ("math.GT/0309136", ("math.GT/0309136", None)),
])
def test_real_ids(text, expected):
    assert parse_id(text) == expected


@pytest.mark.parametrize("text", [
    "", "1706", "1713.03762", "1706.037621", "1706.03762v0", "1706.03762v", "1706.03762\n", "1706.03762/../../x", "../etc/passwd",
    "1706.03762?x=1", "1706.03762#a", "@evil.com/1706.03762", "http://evil.com/1706.03762", "arxiv.org/abs/1706.03762",
    "\u0661\u0667\u0660\u0666.03762", "hep-ex/0307015/..", "cs/99010", "1706.03762 1706.03763", "%2e%2e/1706.03762",
])
def test_anything_else_is_not_an_id(text):
    assert parse_id(text) is None


@pytest.mark.parametrize("text", [
    "1706.03762v2", "arXiv:1706.03762v2", " arxiv: 1706.03762v2 ", "https://arxiv.org/abs/1706.03762v2", "arxiv.org/pdf/1706.03762v2",
    "http://www.arxiv.org/pdf/1706.03762v2.pdf", "https://arxiv.org/abs/1706.03762v2?context=cs#top",
])
def test_pasted_links_are_understood(text):
    assert find_id(text) == ("1706.03762", 2)


@pytest.mark.parametrize("text", ["https://evil.com/abs/1706.03762", "attention is all you need", "https://arxiv.org/list/cs.LG/recent"])
def test_other_text_is_a_search(text):
    assert find_id(text) is None


@pytest.mark.parametrize("text, query", [
    ("flood", "all:flood"),
    ("flood forecasting", 'ti:"flood forecasting" OR (all:flood AND all:forecasting)'),
    ("the art of floods", 'ti:"the art of floods" OR (all:art AND all:floods)'),
    ("BERT: pre-training", 'ti:"BERT pre-training" OR (all:BERT AND all:"pre-training")'),
    ('a") OR cat:cs.AI AND (x', 'ti:"a OR cat cs.AI AND x" OR (all:cat AND all:"cs.AI" AND all:x)'),
    ("to be or not to be", 'ti:"to be or not to be" OR (all:to AND all:be AND all:or AND all:not AND all:to AND all:be)'),
    ("Erd\u0151s", "all:Erd\u0151s"), ("?!", None), ("", None),
])
def test_typed_words_never_become_query_syntax(text, query):
    assert build_query(text) == query


def test_reading_results():
    arxiv = FakeArxiv(feed(entry(), entry("hep-ex/0307015v1", "Electrons", 2003), total=120))
    found = arxiv.client.search("street flooding")
    paper = found.papers[0]
    assert found.total == 120 and [item.full_id for item in found.papers] == ["2101.00001v2", "hep-ex/0307015v1"]
    assert (paper.title, paper.year, paper.category) == ("Forecasting street flooding", 2021, "cs.LG")
    assert paper.authors == ["Ada Marsh", "Paul Dell"] and paper.abstract == "We study floods & streets."
    assert paper.pdf_url == "https://arxiv.org/pdf/2101.00001v2"
    assert arxiv.requests[0].url.host == "export.arxiv.org" and arxiv.requests[0].url.scheme == "https"


def test_an_exact_title_comes_first():
    papers = [entry("2101.00001v1", "Not All Attention Is Needed"), entry("2101.00002v1", "Why Attention Is All You Need Works"),
              entry("2101.00003v1", "Attention Is All You Need")]
    found = FakeArxiv(feed(*papers)).client.search("attention is all you need")
    assert [paper.id[-1] for paper in found.papers] == ["3", "2", "1"]


def test_one_request_fills_five_pages():
    papers = [entry(f"2101.{number:05}v1", f"Paper {number}") for number in range(1, 51)]
    arxiv = FakeArxiv(feed(*papers, total=80))
    pages = [[paper.id for paper in arxiv.client.search("flood", start).papers] for start in range(0, 50, 10)]
    assert len(arxiv.requests) == 1 and [len(page) for page in pages] == [10] * 5
    assert len({paper for page in pages for paper in page}) == 50
    arxiv.client.search("flood", 50)
    assert arxiv.requests[1].url.params["start"] == "50"


def test_requests_wait_three_seconds_for_each_other():
    arxiv = FakeArxiv(pdf=httpx.Response(200, content=b"%PDF-1.7"))
    arxiv.client.search("flood")
    arxiv.client.search("rain")
    arxiv.client.lookup("2101.09999")
    assert len(arxiv.times) == 3
    # The first waits too, because the server may have restarted right after a request.
    assert arxiv.times[0] - 1000 >= 3 and all(b - a >= 3 for a, b in zip(arxiv.times, arxiv.times[1:], strict=False))


def test_downloads_share_the_same_queue(tmp_path):
    arxiv = FakeArxiv(pdf=httpx.Response(200, content=b"%PDF-1.7"))
    arxiv.client.search("flood")
    arxiv.client.download(PAPER, tmp_path / "a.pdf", 1)
    assert arxiv.times[1] - arxiv.times[0] >= 3 and (tmp_path / "a.pdf").read_bytes() == b"%PDF-1.7"


def test_a_long_queue_gives_up_with_a_message():
    turns = Turns(3.0, (clock := Clock()), clock.sleep)
    with turns.take(1), pytest.raises(ArxivError, match="Try again in a minute"):
        with turns.take(0.01):
            pass


def test_the_queue_opens_again_after_an_error():
    turns = Turns(3.0, (clock := Clock()), clock.sleep)
    with pytest.raises(ValueError), turns.take(1):
        raise ValueError
    with turns.take(0.01):
        assert clock.slept[-1] == 3.0


def test_searches_are_cached_for_a_day():
    arxiv = FakeArxiv()
    arxiv.client.search("flood")
    arxiv.client.search("flood")
    assert len(arxiv.requests) == 1
    arxiv.clock.now += 25 * 60 * 60
    arxiv.client.search("flood")
    assert len(arxiv.requests) == 2


def test_a_paper_from_the_results_needs_no_new_request():
    arxiv = FakeArxiv()
    arxiv.client.search("flood")
    assert arxiv.client.lookup("2101.00001", 2).title == "Forecasting street flooding" and len(arxiv.requests) == 1


def test_missing_paper():
    arxiv = FakeArxiv(feed())
    assert arxiv.client.lookup("2301.99999") is None and arxiv.client.search("2301.99999").papers == []


ERROR_ENTRY = "<entry><id>http://arxiv.org/api/errors#bad</id><title>Error</title><published>2021-01-01</published><summary>bad</summary></entry>"


def test_error_entries_are_not_papers():
    assert FakeArxiv(feed(ERROR_ENTRY, total=1)).client.search("flood").papers == []


@pytest.mark.parametrize("replies, requests", [
    ([httpx.Response(503), feed(entry())], 2),
    ([feed(total=9), feed(entry(), total=9)], 2),  # arXiv sometimes sends an empty page by mistake
    ([feed(entry())], 1),
])
def test_one_more_try_when_arxiv_stumbles(replies, requests):
    arxiv = FakeArxiv(replies)
    assert len(arxiv.client.search("flood").papers) == 1 and len(arxiv.requests) == requests


@pytest.mark.parametrize("headers, wait", [({}, 10), ({"retry-after": "25"}, 25), ({"retry-after": "9999"}, 60), ({"retry-after": "soon"}, 10)])
def test_everyone_waits_longer_after_rate_exceeded(headers, wait):
    arxiv = FakeArxiv([httpx.Response(429, headers=headers), feed(entry())])
    arxiv.client.search("flood")
    arxiv.client.search("rain")
    assert [b - a for a, b in zip(arxiv.times, arxiv.times[1:], strict=False)] == [wait, 3]


def test_the_wait_grows_when_arxiv_stays_busy(tmp_path):
    arxiv = FakeArxiv(httpx.Response(429), pdf=httpx.Response(200, content=b"%PDF-1.7"))
    with pytest.raises(ArxivError):
        arxiv.client.search("flood")
    arxiv.client.download(PAPER, tmp_path / "a.pdf", 1)  # downloads wait as well
    assert [b - a for a, b in zip(arxiv.times, arxiv.times[1:], strict=False)] == [10, 30]


@pytest.mark.parametrize("error, told", [(httpx.ReadTimeout("slow"), "too long"), (httpx.ConnectTimeout("no route"), "Check your connection")])
def test_a_slow_arxiv_is_not_called_a_broken_connection(error, told):
    with pytest.raises(ArxivError, match=told):
        FakeArxiv(error).client.search("flood")


@pytest.mark.parametrize("reply, requests", [
    (httpx.Response(503), 2), (httpx.Response(429), 2),
    (httpx.Response(403), 1),  # arXiv treats repeats after a refusal as an attack
    (httpx.ConnectError("no network"), 1), (httpx.Response(200, text="<html>"), 1),
    (httpx.Response(200, text='<!DOCTYPE x [<!ENTITY a "b">]><feed/>'), 1),
])
def test_failed_searches_explain_themselves_and_are_not_cached(reply, requests):
    arxiv = FakeArxiv(reply)
    with pytest.raises(ArxivError, match="Try again|try again"):
        arxiv.client.search("flood")
    assert len(arxiv.requests) == requests
    arxiv.replies["search"] = feed(entry())
    assert arxiv.client.search("flood").papers


# Downloads


def test_redirects_stay_on_arxiv(tmp_path):
    hop = httpx.Response(302, headers={"location": "/pdf/2101.00001v2.pdf"})
    arxiv = FakeArxiv(pdf=[hop, httpx.Response(200, content=b"%PDF-1.7")])
    arxiv.client.download(PAPER, tmp_path / "a.pdf", 1)
    assert arxiv.urls == ["https://arxiv.org/pdf/2101.00001v2", "https://arxiv.org/pdf/2101.00001v2.pdf"]


@pytest.mark.parametrize("target", [
    "https://evil.com/x.pdf", "http://arxiv.org/pdf/1", "https://arxiv.org.evil.com/x", "https://arxiv.org@evil.com/x", "//evil.com/x",
    "http://169.254.169.254/latest", "file:///etc/passwd", "https://arxiv.org:8443/x", "",
])
def test_other_addresses_are_never_visited(tmp_path, target):
    arxiv = FakeArxiv(pdf=httpx.Response(302, headers={"location": target}))
    with pytest.raises(ArxivError):
        arxiv.client.download(PAPER, tmp_path / "a.pdf", 1)
    assert {request.url.host for request in arxiv.requests} == {"arxiv.org"} and len(arxiv.requests) <= 3
    assert all(url.startswith("https://arxiv.org/pdf/2101.00001v2") for url in arxiv.urls)


def test_a_made_up_id_is_never_requested(tmp_path):
    arxiv = FakeArxiv()
    with pytest.raises(ValueError):
        arxiv.client.download(PAPER.model_copy(update={"id": "../../admin"}), tmp_path / "a.pdf", 1)
    assert arxiv.requests == []


@pytest.mark.parametrize("reply, message", [
    (httpx.Response(404), "withdrawn"), (httpx.Response(503), "Try again"), (httpx.ReadTimeout("slow"), "couldn't be downloaded"),
    (httpx.Response(200, content=b"0" * (1024 * 1024 + 1)), "larger than 1 MB"),
])
def test_failed_downloads_explain_themselves(tmp_path, reply, message):
    with pytest.raises(ArxivError, match=message):
        FakeArxiv(pdf=reply).client.download(PAPER, tmp_path / "a.pdf", 1)
