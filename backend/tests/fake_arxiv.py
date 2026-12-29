"""A stand-in for arXiv at the network level, so the real client code runs in tests."""

import httpx

from app.papers.arxiv import ArxivClient, Turns

FEED = """<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/" xmlns:arxiv="http://arxiv.org/schemas/atom" xmlns="http://www.w3.org/2005/Atom">
<title>arXiv Query</title><opensearch:totalResults>{total}</opensearch:totalResults>{entries}</feed>"""
ENTRY = """<entry><id>http://arxiv.org/abs/{id}</id><title>{title}</title><published>{year}-06-12T17:57:34Z</published>
<updated>2023-08-02T00:41:18Z</updated><summary>  We study
 floods &amp; streets. </summary><author><name>Ada Marsh</name></author><author><name>Paul Dell</name></author>
<arxiv:primary_category term="cs.LG"/></entry>"""


def entry(id="2101.00001v2", title="Forecasting street\n  flooding", year=2021) -> str:
    return ENTRY.format(id=id, title=title, year=year)


def feed(*entries: str, total: int | None = None) -> httpx.Response:
    return httpx.Response(200, text=FEED.format(total=len(entries) if total is None else total, entries="".join(entries)))


class Clock:
    """Time that only passes when someone sleeps."""

    def __init__(self):
        self.now = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


class FakeArxiv:
    """`search` and `pdf` are replies, or lists of replies used in turn. The last one repeats."""

    def __init__(self, search=None, pdf=None):
        self.replies = {"search": search or feed(entry()), "pdf": pdf or httpx.Response(404)}
        self.requests: list[httpx.Request] = []
        self.times: list[float] = []
        self.clock = Clock()
        http = httpx.Client(transport=httpx.MockTransport(self._answer), follow_redirects=False)
        self.client = ArxivClient(http, Turns(3.0, self.clock, self.clock.sleep), self.clock)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.times.append(self.clock.now)
        kind = "search" if request.url.path == "/api/query" else "pdf"
        reply = self.replies[kind]
        if isinstance(reply, list):
            reply = reply.pop(0) if len(reply) > 1 else reply[0]
        if isinstance(reply, Exception):
            raise reply
        return httpx.Response(reply.status_code, headers=reply.headers, content=reply.content)

    @property
    def urls(self) -> list[str]:
        return [str(request.url) for request in self.requests]
