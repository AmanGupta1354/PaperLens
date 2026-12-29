"""Searches arXiv and downloads its PDFs.

arXiv asks for at most one request every three seconds over a single connection, so every request
takes turns in one queue. Addresses are built here from a checked id, never from user input.
"""

import re
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import httpx
from pydantic import BaseModel

API = "https://export.arxiv.org/api/query"
SITE = "https://arxiv.org"
HOSTS = {"arxiv.org", "export.arxiv.org"}
GAP_SECONDS = 3.0
# After "Rate exceeded", everyone waits this long: first the shorter time, then the longer one.
COOL_DOWN_SECONDS = (10.0, 30.0)
MAX_COOL_DOWN = 60.0
BUSY = (429, 500, 502, 503, 504)
PAGE_SIZE = 10
# One request fills five pages, which saves requests and lets us move title matches to the top.
REQUEST_SIZE = 50
MAX_START = 1000
# arXiv adds papers once a day and asks for the same search at most once a day.
CACHE_SECONDS = 24 * 60 * 60
CACHE_ENTRIES = 200
DOWNLOAD_SECONDS = 120
# arXiv often needs 15 seconds for a search, so someone may have to wait for the one before.
SEARCH_PATIENCE = 45
DOWNLOAD_PATIENCE = 300
CHUNK = 64 * 1024

NEW_ID = r"\d{2}(?:0[1-9]|1[0-2])\.\d{4,5}"
OLD_ID = r"[a-z]+(?:-[a-z]+)?(?:\.[A-Z]{2})?/\d{2}(?:0[1-9]|1[0-2])\d{3}"
ID = re.compile(rf"(?P<id>{NEW_ID}|{OLD_ID})(?:v(?P<version>[1-9]\d{{0,2}}))?", re.ASCII)
# What people paste: "arXiv:1706.03762", "https://arxiv.org/abs/1706.03762v7" or ".../pdf/1706.03762.pdf".
PASTED = re.compile(r"(?:arxiv:\s*|(?:https?://)?(?:www\.|export\.)?arxiv\.org/(?:abs|pdf|html)/)?(?P<rest>\S+?)(?:\.pdf)?/?(?:[?#]\S*)?", re.IGNORECASE)
STOPWORDS = frozenset(
    "a an and andnot are as at be by for from how in is it its not of on or that the this to via was what when which with you".split()
)
ATOM = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom", "o": "http://a9.com/-/spec/opensearch/1.1/"}


class ArxivError(Exception):
    """Something went wrong with arXiv. The message is written for the user."""


class ArxivPaper(BaseModel):
    id: str  # without a version
    version: int
    title: str
    authors: list[str]
    abstract: str
    year: int  # of the first version
    category: str

    @property
    def full_id(self) -> str:
        return f"{self.id}v{self.version}"

    @property
    def page_url(self) -> str:
        return f"{SITE}/abs/{self.full_id}"

    @property
    def pdf_url(self) -> str:
        return f"{SITE}/pdf/{self.full_id}"


class SearchResults(BaseModel):
    papers: list[ArxivPaper]
    total: int


def parse_id(text: str) -> tuple[str, int | None] | None:
    """Return (id, version) when the text is exactly an arXiv id, else None."""
    match = ID.fullmatch(text)
    return (match["id"], int(match["version"]) if match["version"] else None) if match else None


def find_id(text: str) -> tuple[str, int | None] | None:
    """Like parse_id, but also understands a pasted link or "arXiv:" in front."""
    match = PASTED.fullmatch(text.strip())
    return parse_id(match["rest"]) if match else None


def build_query(text: str) -> str | None:
    """Turn typed words into an arXiv query that favours titles containing exactly those words."""
    # Only letters, digits, dots and hyphens get through, so nobody can write query syntax by accident.
    words = [word.strip(".-") for word in re.findall(r"[^\W_]+(?:[.-][^\W_]+)*", text)]
    words = [word for word in words if word][:20]
    if not words:
        return None
    useful = [word for word in words if word.lower() not in STOPWORDS] or words
    everywhere = " AND ".join(f'all:"{word}"' if "-" in word or "." in word else f"all:{word}" for word in useful)
    if len(words) == 1:
        return everywhere
    return f'ti:"{" ".join(words)}" OR ({everywhere})'


def _title_matches_first(papers: list[ArxivPaper], text: str) -> list[ArxivPaper]:
    """arXiv can rank "Attention Is All You Need" 29th for its own title."""

    def plain(words: str) -> str:
        return f" {' '.join(re.findall(r'[^\W_]+', words.lower()))} "

    wanted = plain(text)
    return sorted(papers, key=lambda paper: 0 if plain(paper.title) == wanted else 1 if wanted in plain(paper.title) else 2)


class Turns:
    """Lets one request through at a time, with a pause after each."""

    def __init__(self, gap: float, clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        self._gap, self._clock, self._sleep = gap, clock, sleep
        self._lock = threading.Lock()
        self._pause = 0.0
        # A restart may come right after a request, so the first one waits as well.
        self._free_at = clock() + gap

    def pause(self, seconds: float) -> None:
        """Hold every request for a while. Call it while holding the turn."""
        self._pause = seconds

    @contextmanager
    def take(self, patience: float) -> Iterator[None]:
        if not self._lock.acquire(timeout=patience):
            raise ArxivError("Many people are using arXiv through PaperLens right now. Try again in a minute.")
        try:
            wait = self._free_at - self._clock()
            if wait > 0:
                self._sleep(wait)
            yield
        finally:
            self._free_at = self._clock() + max(self._gap, self._pause)
            self._pause = 0.0
            self._lock.release()


def _text(entry: ElementTree.Element, path: str) -> str:
    return " ".join((entry.findtext(path, "", ATOM) or "").split())


def read_feed(xml: bytes) -> SearchResults:
    if b"<!DOCTYPE" in xml[:2000] or b"<!ENTITY" in xml:
        raise ArxivError("arXiv sent an answer that can't be read. Try again in a minute.")
    try:
        feed = ElementTree.fromstring(xml)
    except ElementTree.ParseError as error:
        raise ArxivError("arXiv sent an answer that can't be read. Try again in a minute.") from error
    papers = []
    for entry in feed.findall("a:entry", ATOM):
        # Errors arrive as entries too, with an address under /api/errors instead of /abs/.
        found = parse_id(_text(entry, "a:id").partition("/abs/")[2])
        title, published = _text(entry, "a:title"), _text(entry, "a:published")
        if not found or not title or not published[:4].isdigit():
            continue
        category = entry.find("x:primary_category", ATOM)
        papers.append(ArxivPaper(
            id=found[0], version=found[1] or 1, title=title, abstract=_text(entry, "a:summary"),
            authors=[name for author in entry.findall("a:author", ATOM) if (name := _text(author, "a:name"))],
            year=int(published[:4]), category=category.get("term", "") if category is not None else "",
        ))
    total = _text(feed, "o:totalResults")
    return SearchResults(papers=papers, total=int(total) if total.isdigit() else len(papers))


def _wanted_pause(response: httpx.Response, usual: float) -> float:
    wanted = response.headers.get("retry-after", "")
    return min(max(usual, float(wanted)), MAX_COOL_DOWN) if wanted.isdigit() else usual


class ArxivClient:
    def __init__(self, http: httpx.Client | None = None, turns: Turns | None = None, clock: Callable[[], float] = time.monotonic):
        self._http = http or httpx.Client(timeout=httpx.Timeout(30, connect=10), follow_redirects=False)
        self._turns = turns or Turns(GAP_SECONDS)
        self._clock = clock
        self._cache: dict[tuple, tuple[float, SearchResults]] = {}
        self._papers: dict[str, ArxivPaper] = {}

    def search(self, text: str, start: int = 0) -> SearchResults:
        """Search by words, or show one paper when the text is its id or link."""
        if found := find_id(text):
            paper = self.lookup(*found) if start == 0 else None
            return SearchResults(papers=[paper] if paper else [], total=1 if paper else 0)
        query = build_query(text)
        if not query:
            return SearchResults(papers=[], total=0)
        first = start - start % REQUEST_SIZE
        results = self._ask(
            search_query=query, start=first, max_results=REQUEST_SIZE, sortBy="relevance", sortOrder="descending"
        )
        papers = _title_matches_first(results.papers, text)[start - first :][:PAGE_SIZE]
        return SearchResults(papers=papers, total=results.total)

    def lookup(self, arxiv_id: str, version: int | None = None) -> ArxivPaper | None:
        """One paper by id. Without a version, the newest one."""
        if version and (known := self._papers.get(f"{arxiv_id}v{version}")):
            return known
        wanted = f"{arxiv_id}v{version}" if version else arxiv_id
        return next((paper for paper in self._ask(id_list=wanted, max_results=1).papers if paper.id == arxiv_id), None)

    def _ask(self, **params) -> SearchResults:
        key = tuple(sorted(params.items()))
        if cached := self._cached(key):
            return cached
        for attempt, cool_down in enumerate(COOL_DOWN_SECONDS, 1):
            with self._turns.take(SEARCH_PATIENCE):
                # The same search may have finished while this one waited.
                if cached := self._cached(key):
                    return cached
                try:
                    response = self._http.get(API, params=params)
                except httpx.ReadTimeout as error:
                    raise ArxivError("arXiv is taking too long to answer. Try again in a minute.") from error
                except httpx.HTTPError as error:
                    raise ArxivError("arXiv can't be reached. Check your connection, then try again.") from error
                if response.status_code in BUSY:
                    self._turns.pause(_wanted_pause(response, cool_down))
            if response.status_code == 200:
                results = read_feed(response.content)
                # arXiv sometimes returns an empty page for a search that has results.
                if results.papers or results.total <= params.get("start", 0) or attempt == 2:
                    self._remember(key, results)
                    return results
            elif response.status_code not in BUSY:
                break
        raise ArxivError("arXiv isn't answering searches right now. Try again in a minute.")

    def _cached(self, key: tuple) -> SearchResults | None:
        saved = self._cache.get(key)
        return saved[1] if saved and self._clock() - saved[0] < CACHE_SECONDS else None

    def _remember(self, key: tuple, results: SearchResults) -> None:
        self._cache.pop(key, None)
        for cache, limit in ((self._cache, CACHE_ENTRIES), (self._papers, CACHE_ENTRIES * REQUEST_SIZE)):
            while len(cache) >= limit:
                cache.pop(next(iter(cache)))
        self._cache[key] = (self._clock(), results)
        self._papers.update({paper.full_id: paper for paper in results.papers})

    def download(self, paper: ArxivPaper, path: Path, max_mb: int) -> None:
        """Save the paper's PDF. Follows redirects only while they stay on arXiv."""
        if parse_id(paper.full_id) != (paper.id, paper.version):
            raise ValueError("Not an arXiv id")
        url = paper.pdf_url
        path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(3):
            with self._turns.take(DOWNLOAD_PATIENCE):
                try:
                    next_url = self._save(url, path, max_mb)
                except httpx.HTTPError as error:
                    raise ArxivError("The PDF couldn't be downloaded from arXiv. Try again in a minute.") from error
            if next_url is None:
                return
            parts = urlsplit(next_url)
            if parts.scheme != "https" or parts.netloc not in HOSTS:
                break
            url = next_url
        raise ArxivError("arXiv sent an unexpected answer instead of the PDF. Try again later.")

    def _save(self, url: str, path: Path, max_mb: int) -> str | None:
        """Write the file and return None, or return the address arXiv redirects to."""
        started = self._clock()
        with self._http.stream("GET", url) as response:
            if response.is_redirect:
                return urljoin(url, response.headers.get("location", ""))
            if response.status_code == 404:
                raise ArxivError("arXiv has no PDF for this paper. It may have been withdrawn.")
            if response.status_code != 200:
                self._turns.pause(_wanted_pause(response, COOL_DOWN_SECONDS[-1]))
                raise ArxivError("arXiv isn't sending PDFs right now. Try again in a few minutes.")
            size = 0
            with path.open("wb") as target:
                for chunk in response.iter_bytes(CHUNK):
                    size += len(chunk)
                    if size > max_mb * 1024 * 1024:
                        raise ArxivError(f"This paper's PDF is larger than {max_mb} MB, so it can't be analysed.")
                    if self._clock() - started > DOWNLOAD_SECONDS:
                        raise ArxivError("Downloading the PDF from arXiv took too long. Try again later.")
                    target.write(chunk)
        return None

    def close(self) -> None:
        self._http.close()
