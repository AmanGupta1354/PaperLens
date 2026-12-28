"""Asks for structured answers, retrying and switching provider when needed."""

import json
import logging
import re
import time
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .providers import Provider, ProviderError

log = logging.getLogger(__name__)
Answer = TypeVar("Answer", bound=BaseModel)

MAX_WAIT_SECONDS = 20
# A provider that has already used this long doesn't get another try.
MAX_SECONDS_BEFORE_RETRY = 30
ATTEMPTS = 3


class LLMUnavailable(Exception):
    """No provider could answer. The message is written for the user."""


class LLMClient:
    def __init__(
        self, providers: list[Provider], sleep: Callable[[float], None] = time.sleep, max_wait: float = MAX_WAIT_SECONDS
    ):
        self.providers = providers
        self._max_wait = max_wait
        self._sleep = sleep

    def ask(
        self,
        schema: type[Answer],
        build_prompt: Callable[[int], tuple[str, str]],
        on_provider: Callable[[Provider, str | None], None] = lambda provider, problem: None,
    ) -> tuple[Answer, Provider]:
        """Return a validated answer and the provider that gave it.

        `build_prompt` gets the provider's input limit in tokens and returns
        (system, user), so smaller models receive a shorter paper.
        """
        if not self.providers:
            raise LLMUnavailable("No language model is set up. Add a key to .env and restart the backend.")
        problems: list[str] = []
        for provider in self.providers:
            on_provider(provider, problems[-1] if problems else None)
            system, user = build_prompt(provider.max_input_tokens)
            try:
                return self._ask_one(provider, schema, system, user), provider
            except ProviderError as error:
                problems.append(f"{provider.label} {error.reason}")
                log.warning("%s (%s) %s", provider.label, provider.model, error.reason)
        raise LLMUnavailable(". ".join(problems) + ".")

    def _ask_one(
        self, provider: Provider, schema: type[Answer], system: str, user: str
    ) -> Answer:
        json_schema: dict | None = strict_schema(schema)
        prompt = user
        started = time.monotonic()
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return schema.model_validate_json(
                    _strip_fences(provider.complete(system, prompt, json_schema))
                )
            except ValidationError as error:
                if attempt == ATTEMPTS:
                    raise ProviderError("didn't answer in the expected format") from error
                problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'answer'}: {e['msg']}" for e in error.errors()[:5])
                prompt = f"{user}\n\nYour last answer didn't fit the required format. Fix this: {problems}."
            except ProviderError as error:
                last = attempt == ATTEMPTS or time.monotonic() - started > MAX_SECONDS_BEFORE_RETRY
                if error.bad_request and json_schema and not last:
                    # Ask in words instead for models that refuse a schema.
                    shape = json.dumps(json_schema)
                    json_schema = None
                    user = f"{user}\n\nReply with JSON only, matching this JSON schema:\n{shape}"
                    prompt = user
                elif error.retry_after is not None and error.retry_after <= self._max_wait and not last:
                    self._sleep(error.retry_after)
                else:
                    raise
        raise ProviderError("didn't answer")


def _strip_fences(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL)
    return match.group(1) if match else text


def strict_schema(model: type[BaseModel]) -> dict:
    """Flatten a Pydantic schema into the form strict JSON modes accept."""
    raw = model.model_json_schema()
    definitions = raw.pop("$defs", {})

    def clean(node):
        if isinstance(node, list):
            return [clean(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return clean(definitions[node["$ref"].split("/")[-1]])
        result = {
            key: ({name: clean(value) for name, value in node["properties"].items()} if key == "properties" else clean(value))
            for key, value in node.items()
            if key not in ("title", "default")
        }
        if result.get("type") == "object":
            result["additionalProperties"] = False
            result["required"] = list(result.get("properties", {}))
        return result

    return clean(raw)
