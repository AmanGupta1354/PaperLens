"""Provider choice, fallback, retries and error messages."""

import json

import httpx
import pytest
from pydantic import BaseModel

from app.agent.overview import Overview
from app.config import Settings
from app.llm import providers as providers_module
from app.llm.client import LLMClient, LLMUnavailable, strict_schema
from app.llm.providers import ProviderError, build_providers
from tests.fakes import FakeProvider


class Reply(BaseModel):
    word: str


OK = {"word": "yes"}
prompt = lambda limit: ("system", f"limit {limit}")  # noqa: E731


def settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


def ask(*fakes, sleeps=None):
    return LLMClient(list(fakes), sleep=(sleeps if sleeps is not None else []).append).ask(Reply, prompt)


def test_providers_follow_env_order_and_skip_missing_keys():
    built = build_providers(settings(llm_provider="gemini", llm_fallbacks="nvidia, groq", gemini_api_key="g", groq_api_key="q"))
    assert [p.name for p in built] == ["gemini", "groq"]
    assert build_providers(settings(llm_provider="ollama"))[0].local
    assert build_providers(settings(llm_provider="gemini")) == []


def test_unknown_provider_is_explained():
    with pytest.raises(ValueError, match="Use gemini, nvidia, groq or ollama"):
        build_providers(settings(llm_provider="gork"))


def test_keys_never_appear_when_printed():
    config = settings(gemini_api_key="super-secret", llm_provider="gemini")
    assert "super-secret" not in repr(config) + repr(build_providers(config))


def test_falls_back_and_uses_the_next_providers_limit():
    first = FakeProvider(ProviderError("rejected the API key"), name="first")
    second = FakeProvider(OK, name="second", max_input_tokens=777)
    answer, used = ask(first, second)
    assert answer.word == "yes" and used is second
    assert "limit 777" in second.calls[0][1]


def test_waits_for_short_rate_limits_only():
    sleeps = []
    ask(FakeProvider(ProviderError("busy", retry_after=3), OK), sleeps=sleeps)
    assert sleeps == [3]
    slow, backup = FakeProvider(ProviderError("busy", retry_after=600), name="slow"), FakeProvider(OK, name="backup")
    sleeps.clear()
    assert ask(slow, backup, sleeps=sleeps)[1] is backup and sleeps == []


def test_chat_does_not_queue_behind_a_rate_limit():
    busy, backup = FakeProvider(ProviderError("busy", retry_after=10), name="busy"), FakeProvider(OK, name="backup")
    sleeps = []
    client = LLMClient([busy, backup], sleep=sleeps.append, max_wait=3)
    assert client.ask(Reply, prompt)[1] is backup and sleeps == []


def test_invalid_json_is_retried_with_the_problem():
    fake = FakeProvider('{"wrong": 1}', '```json\n{"word": "yes"}\n```')
    assert ask(fake)[0].word == "yes"
    assert "word" in fake.calls[1][1]


def test_model_without_schema_support_is_asked_in_words():
    fake = FakeProvider(ProviderError("refused", bad_request=True), OK)
    ask(fake)
    assert fake.calls[1][2] is None and "JSON schema" in fake.calls[1][1]


def test_a_slow_failure_moves_on_instead_of_retrying(monkeypatch):
    clock = iter([0, 64, 128, 200])
    monkeypatch.setattr("app.llm.client.time.monotonic", lambda: next(clock))
    slow = FakeProvider(ProviderError("is having problems", retry_after=2), name="slow")
    backup = FakeProvider(OK, name="backup")
    assert ask(slow, backup)[1] is backup and len(slow.calls) == 1


def test_plain_retry_leaves_out_optional_settings(monkeypatch):
    sent = hosted(monkeypatch, body={"choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}]})
    build_providers(settings(llm_provider="gemini", gemini_api_key="k"))[0].complete("s", "u", None)
    assert "reasoning_effort" not in sent["body"] and "response_format" not in sent["body"]


def test_all_failures_are_reported_together():
    with pytest.raises(LLMUnavailable, match="First rejected the API key. Second can't be reached."):
        ask(FakeProvider(ProviderError("rejected the API key"), name="first"),
            FakeProvider(ProviderError("can't be reached"), name="second"))
    with pytest.raises(LLMUnavailable, match="Add a key to .env"):
        ask()


def test_schema_is_flat_and_strict():
    schema = strict_schema(Overview)
    assert "$ref" not in json.dumps(schema) and "$defs" not in schema
    evidence = schema["properties"]["problem"]["properties"]["evidence"]["items"]
    assert evidence["additionalProperties"] is False and evidence["required"] == ["page", "quote"]


def hosted(monkeypatch, status=200, body=None, headers=None, text=None):
    sent = {}

    def post(url, json, headers, timeout, _reply_headers=headers):
        sent.update(url=url, body=json, headers=headers)
        kwargs = {"text": text} if text is not None else {"json": body or {}}
        return httpx.Response(status, headers=_reply_headers, **kwargs)

    monkeypatch.setattr(providers_module.httpx, "post", post)
    return sent


def test_hosted_request_shape(monkeypatch):
    sent = hosted(monkeypatch, body={"choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}]})
    groq = build_providers(settings(llm_provider="groq", groq_api_key=" gsk_x \n"))[0]
    assert groq.complete("s", "u", {"type": "object"}) == "hi"
    assert sent["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer gsk_x"
    assert sent["body"]["response_format"]["json_schema"]["strict"] is True
    # Groq's base plan counts both of these against 8,000 tokens a minute.
    assert sent["body"]["reasoning_effort"] == "low"
    assert groq.max_input_tokens + sent["body"]["max_tokens"] <= 8000


@pytest.mark.parametrize("status, text, reason", [
    (401, "", "rejected the API key"), (404, "", "model named in .env"), (429, "", "over its rate limit"),
    (503, "", "having problems"), (400, '{"message": "API key not valid"}', "rejected the API key"),
    (400, '{"message": "schema"}', "refused the request"),
])
def test_http_errors_become_plain_reasons(monkeypatch, status, text, reason):
    hosted(monkeypatch, status=status, text=text)
    provider = build_providers(settings(llm_provider="gemini", gemini_api_key="super-secret"))[0]
    with pytest.raises(ProviderError) as caught:
        provider.complete("s", "u", {"type": "object"})
    assert reason in caught.value.reason and "super-secret" not in caught.value.reason
