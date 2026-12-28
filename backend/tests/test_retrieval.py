"""Splitting papers into passages and finding them again."""

import sys
from types import SimpleNamespace

import pytest
from qdrant_client import QdrantClient

from app.papers.parser import Page, ParsedPaper, Section, parse_pdf
from app.retrieval.embeddings import LocalEmbedder
from app.retrieval.passages import MAX_CHARS, split_paper
from app.retrieval.store import PassageStore
from tests.fakes import FakeEmbedder


@pytest.fixture
def store():
    return PassageStore(QdrantClient(":memory:"), FakeEmbedder())


def paper_about(*topics: str) -> ParsedPaper:
    sections = [
        Section(title=topic, level=1, page=i + 1, parts=[Page(number=i + 1, text=f"This part explains {topic} in detail.")])
        for i, topic in enumerate(topics)
    ]
    return ParsedPaper(title="T", pages=[part for s in sections for part in s.parts], sections=sections)


def test_every_passage_comes_from_one_page(sample_pdf):
    paper = parse_pdf(sample_pdf, "x")
    pages = {page.number: page.text for page in paper.pages}
    for passage in split_paper(paper):
        assert all(line in pages[passage.page] for line in passage.text.splitlines())


def test_passages_cover_everything_and_stay_short():
    lines = [f"Line {i} has some ordinary words in it" + ("." if i % 3 == 0 else "") for i in range(200)]
    paper = ParsedPaper(title="T", pages=[], sections=[
        Section(title="Method", level=1, page=1, parts=[Page(number=1, text="\n".join(lines))])
    ])
    passages = split_paper(paper)
    found = [line for passage in passages for line in passage.text.splitlines()]
    assert set(found) == set(lines)
    assert max(len(passage.text) for passage in passages) <= MAX_CHARS + 60
    # Neighbours share a little text, so a sentence at the cut isn't lost.
    assert passages[0].text.splitlines()[-1] in passages[1].text


def test_search_finds_the_right_passage_and_only_in_this_paper(store):
    first, second = paper_about("gauges", "elevation"), paper_about("elevation", "vaccines")
    store.ensure("a", first)
    store.ensure("b", second)
    assert store.search("a", "tell me about elevation", 5)[0] == 1
    assert len(store.search("a", "vaccines", 50)) == 2
    assert store.search("unknown", "elevation", 5) == []


def test_a_paper_is_indexed_once_and_again_only_if_it_changed(store):
    store.ensure("a", paper_about("gauges", "elevation"))
    store.ensure("a", paper_about("gauges", "elevation"))
    assert store._embedder.indexed == 1
    assert len(store.ensure("a", paper_about("gauges", "elevation", "tides"))) == 3
    assert store._embedder.indexed == 2 and len(store.search("a", "gauges", 50)) == 3


def test_a_paper_without_text_is_harmless(store):
    assert store.ensure("a", ParsedPaper(title="T", pages=[], sections=[])) == []


@pytest.mark.parametrize("downloaded, expected", [(True, [True]), (False, [True, False])])
def test_search_model_uses_the_internet_only_for_the_first_download(monkeypatch, downloaded, expected):
    tries = []

    def load(name, device, local_files_only=False):
        tries.append(local_files_only)
        if local_files_only and not downloaded:
            raise OSError("not on this computer")
        return SimpleNamespace(encode=lambda texts, **_: SimpleNamespace(tolist=lambda: [[1.0] for _ in texts]))

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=load))
    embedder = LocalEmbedder("some-model")
    embedder.query("a")
    embedder.query("b")
    assert tries == expected
