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


def _aspect(verdict="fine", page=0, quote="", problem="", fix="", severity="medium", look_for="") -> dict:
    return {"what_the_paper_does": "Checked.", "page": page, "quote": quote, "verdict": verdict, "severity": severity,
            "look_for": look_for, "problem": problem, "fix": fix}


def methodology(**aspects: dict) -> dict:
    names = ("baselines", "ablation", "data_leakage", "repeated_runs", "measures", "repeatability")
    return {"kind_of_paper": "experiment", **{name: _aspect(**aspects.get(name, {})) for name in names}}


def unclear(quote: str, page: int = 1, type: str = "Unclear reference", effect: str = "misleads") -> dict:
    return {"page": page, "quote": quote, "type": type, "problem": "Readers may stumble.", "effect": effect, "fix": "Reword it."}


def claim(quote: str, page: int = 1, kind: str = "generality", verdict: str = "unsupported") -> dict:
    return {"page": page, "quote": quote, "kind": kind, "evidence": "None.", "verdict": verdict, "type": "Too general",
            "problem": "It goes too far.", "fix": "Tone it down."}


def strength(quote: str, page: int = 1, aspect: str = "results", shown_by: str = "work_done", title: str = "Clear gain") -> dict:
    return {"page": page, "quote": quote, "shown_by": shown_by, "aspect": aspect, "title": title, "why": "It helps."}


def ruling(id: int, verdict: str = "holds", severity: str = "high", proof: tuple[int, str] = (0, ""), same_as: str = "") -> dict:
    return {"id": id, "reason": "Checked.", "verdict": verdict, "proof_page": proof[0], "proof_quote": proof[1],
            "same_as": same_as, "severity": severity}


# What each review step gets when a test doesn't say otherwise: nothing to report.
QUIET_REVIEW = {
    "lines": {"lines": [unclear("Nothing here is hard to read at all.", effect="fine")]},
    "claims": {"claims": [claim("Nothing here goes too far at all.", verdict="supported")]},
    "kind_of_paper": methodology(),
    "items": {"items": [{"id": 1, "number": "0", "measures": "", "table": "", "row": "", "column": "", "table_value": "", "verdict": "not_in_tables"}]},
    "rulings": {"rulings": [ruling(0)]},
    "strengths": {"strengths": [strength("Nothing here is worth any praise.", shown_by="authors_say_so")]},
}


class FakeProvider(Provider):
    """Replies with each item in turn, repeating the last. Exceptions are raised.

    Review steps run at the same time, so their replies are chosen by the schema they
    ask for: `review={"claims": {...}}` answers the call whose schema has "claims".
    """

    def __init__(
        self, *replies, name: str = "fake", max_input_tokens: int = 50_000, local: bool = False, review: dict | None = None
    ):
        super().__init__(name, name.title(), f"{name}-model", max_input_tokens, 2000, local)
        self.replies = list(replies) or [GOOD_OVERVIEW]
        self.calls: list[tuple[str, str, dict | None]] = []
        self.review = {**QUIET_REVIEW, **(review or {})}
        self.review_calls: dict[str, tuple[str, str]] = {}

    def complete(self, system, user, schema):
        kind = next((key for key in self.review if key in (schema or {}).get("properties", {})), None)
        if kind:
            self.review_calls[kind] = (system, user)
            if isinstance(self.review[kind], Exception):
                raise self.review[kind]
            return json.dumps(self.review[kind])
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
