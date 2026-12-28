"""One small adapter per kind of language model API."""

from dataclasses import dataclass, field

import httpx

from ..config import Settings


class ProviderError(Exception):
    """A call failed. `retry_after` is set when trying again soon may work."""

    def __init__(self, reason: str, *, retry_after: float | None = None, bad_request: bool = False):
        super().__init__(reason)
        self.reason = reason
        self.retry_after = retry_after
        self.bad_request = bad_request


@dataclass
class Provider:
    name: str
    label: str
    model: str
    max_input_tokens: int
    # Includes hidden reasoning, which the hosted models count as output.
    max_output_tokens: int
    # True when nothing sent to this provider leaves the user's computer.
    local: bool = False

    def complete(self, system: str, user: str, schema: dict | None) -> str:
        raise NotImplementedError


@dataclass
class OpenAICompatible(Provider):
    """Gemini, NVIDIA and Groq all accept the OpenAI chat format."""

    base_url: str = ""
    api_key: str = field(default="", repr=False)
    extra: dict = field(default_factory=dict)
    timeout: float = 75

    def complete(self, system: str, user: str, schema: dict | None) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": self.max_output_tokens,
        }
        # Without a schema this is a plain retry, so every optional setting is left out.
        if schema:
            body.update(self.extra)
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            }
        data = _post(
            f"{self.base_url}/chat/completions", body, self.timeout,
            {"Authorization": f"Bearer {self.api_key}"}, sent_schema=schema is not None,
        )
        try:
            choice = data["choices"][0]
            content = choice["message"].get("content")
        except (KeyError, IndexError, TypeError) as error:
            raise ProviderError("sent an unexpected response") from error
        if choice.get("finish_reason") == "length":
            raise ProviderError("ran out of room for its answer")
        if not content:
            raise ProviderError("sent an empty answer")
        return content


@dataclass
class Ollama(Provider):
    """Uses Ollama's own API because the context size can't be set through the OpenAI format."""

    base_url: str = ""
    context_tokens: int = 8192
    timeout: float = 900

    def complete(self, system: str, user: str, schema: dict | None) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "options": {"num_ctx": self.context_tokens, "num_predict": self.max_output_tokens, "temperature": 0},
        }
        if schema:
            body["format"] = schema
        data = _post(f"{self.base_url}/api/chat", body, self.timeout, {}, sent_schema=schema is not None)
        content = (data.get("message") or {}).get("content") if isinstance(data, dict) else None
        if not content:
            raise ProviderError("sent an empty answer")
        return content


def _post(url: str, body: dict, timeout: float, headers: dict, *, sent_schema: bool) -> dict:
    try:
        response = httpx.post(url, json=body, headers=headers, timeout=httpx.Timeout(timeout, connect=10))
    except httpx.ConnectError as error:
        raise ProviderError("can't be reached") from error
    except httpx.TimeoutException as error:
        raise ProviderError("took too long to answer") from error
    except httpx.HTTPError as error:
        raise ProviderError("had a connection problem") from error

    status = response.status_code
    if status == 200:
        try:
            return response.json()
        except ValueError as error:
            raise ProviderError("sent an unexpected response") from error
    if status in (401, 403):
        raise ProviderError("rejected the API key")
    if status == 404:
        raise ProviderError("doesn't offer the model named in .env")
    if status == 413:
        raise ProviderError("says the paper is too long for its limits")
    if status == 429:
        raise ProviderError("is over its rate limit", retry_after=_retry_after(response))
    if status >= 500:
        raise ProviderError("is having problems", retry_after=2)
    # Some models refuse a JSON schema or a thinking setting. Others report a bad key as a 400.
    if "api key" in response.text.lower() or "api_key" in response.text.lower():
        raise ProviderError("rejected the API key")
    raise ProviderError(f"refused the request (error {status})", bad_request=sent_schema)


def _retry_after(response: httpx.Response) -> float:
    try:
        return max(1.0, float(response.headers.get("retry-after", "")))
    except ValueError:
        return 5.0


def build_providers(settings: Settings, first: str = "") -> list[Provider]:
    """`first` if given, then the main provider, then the fallbacks. Those without a key are skipped."""
    names = [*first.split(","), settings.llm_provider, *settings.llm_fallbacks.split(",")]
    providers: list[Provider] = []
    for name in dict.fromkeys(name.strip().lower() for name in names):
        if not name:
            continue
        provider = _build(name, settings)
        if provider:
            providers.append(provider)
    return providers


def _build(name: str, settings: Settings) -> Provider | None:
    if name == "ollama":
        window = settings.ollama_context_tokens
        return Ollama(
            name, "Ollama", settings.ollama_model,
            max_input_tokens=window * 3 // 4, max_output_tokens=window // 4,
            local=True, base_url=settings.ollama_base_url.rstrip("/"), context_tokens=window,
        )
    if name == "gemini":
        label, model, key = "Gemini", settings.gemini_model, settings.gemini_api_key
        # Finding and copying lines needs little thinking, and more of it took over a minute.
        thinking = "minimal"
        url, limits = "https://generativelanguage.googleapis.com/v1beta/openai", (120_000, 12_000)
    elif name == "nvidia":
        label, model, key = "NVIDIA", settings.nvidia_model, settings.nvidia_api_key
        thinking = "none"
        url, limits = "https://integrate.api.nvidia.com/v1", (100_000, 12_000)
    elif name == "groq":
        # Groq counts input and requested output together against its per-minute limit.
        label, model, key = "Groq", settings.groq_model, settings.groq_api_key
        thinking = "low"
        url, limits = "https://api.groq.com/openai/v1", (settings.groq_max_input_tokens, 2_800)
    else:
        raise ValueError(f"Unknown provider '{name}' in .env. Use gemini, nvidia, groq or ollama.")

    secret = key.get_secret_value().strip()
    if not secret:
        return None
    return OpenAICompatible(
        name, label, model, max_input_tokens=limits[0], max_output_tokens=limits[1],
        base_url=url, api_key=secret, extra={"reasoning_effort": thinking},
    )
