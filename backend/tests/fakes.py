"""Stand-ins for the language and search models, so tests need no key and no network."""

import json
import re
import zlib

from app.llm.providers import Provider, ProviderError


def field(summary: str, *evidence: tuple[int, str]) -> dict:
    return {"found": True, "summary": summary, "evidence": [{"page": page, "quote": quote} for page, quote in evidence]}


GOOD_OVERVIEW = {
    "problem": field("Few cities have enough gauges.", (1, "Forecasts therefore miss the short, local storms that cause most street flooding.")),
    "method": field("A graph network over streets.", (1, "GaugeNet represents each street junction as a node and each street as an edge.")),
    "dataset": field(
        "1,240 storms.",
        (1, "We use 1,240 storm events recorded in three cities between 2014 and 2022."),
        (1, "We use 9,999 storm events recorded in twelve cities between 1990 and 2022."),  # invented
    ),
    "results": field("Error falls to 6.8 cm.", (2, "The gain is largest in the first hour, where error falls by half.")),
    "limitations": {"found": False, "summary": "", "evidence": []},
}


class FakeProvider(Provider):
    """Replies with each item in turn, repeating the last. Exceptions are raised."""

    def __init__(self, *replies, name: str = "fake", max_input_tokens: int = 50_000, local: bool = False):
        super().__init__(name, name.title(), f"{name}-model", max_input_tokens, 2000, local)
        self.replies = list(replies) or [GOOD_OVERVIEW]
        self.calls: list[tuple[str, str, dict | None]] = []

    def complete(self, system, user, schema):
        self.calls.append((system, user, schema))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply)


def chat_reply(*statements: tuple[str, int, str], verdict: str = "answered") -> dict:
    items = [{"evidence": [{"page": page, "quote": quote}], "text": text} for text, page, quote in statements]
    return {"verdict": verdict, "statements": items or [{"evidence": [{"page": 0, "quote": ""}], "text": ""}]}


class FakeEmbedder:
    """Texts that share words get similar vectors."""

    name = "fake-embedder"

    def __init__(self):
        self.indexed = 0
        self.broken = False

    def _vector(self, text: str) -> list[float]:
        vector = [0.01] * 512
        for word in set(re.findall(r"[a-z]{4,}", text.lower())):
            vector[zlib.crc32(word.encode()) % 512] += 1.0
        return vector

    def passages(self, texts):
        if self.broken:
            raise RuntimeError("model missing")
        self.indexed += 1
        return [self._vector(text) for text in texts]

    def query(self, text):
        return self._vector(text)


__all__ = ["GOOD_OVERVIEW", "FakeEmbedder", "FakeProvider", "ProviderError", "chat_reply", "field"]
