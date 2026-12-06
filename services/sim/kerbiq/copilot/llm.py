"""LLM provider client for the Policy Copilot.

Speaks the OpenAI-compatible ``/chat/completions`` protocol, which Cerebras,
NVIDIA Build, Groq, OpenRouter, SambaNova and others serve, so the model is
chosen with environment variables alone:

- ``KERBIQ_COPILOT_API_KEY``  (secret; read from the environment only)
- ``KERBIQ_COPILOT_PROVIDER`` (a name from ``PROVIDERS``) or
  ``KERBIQ_COPILOT_BASE_URL`` (any OpenAI-compatible base URL; wins if both set)
- ``KERBIQ_COPILOT_MODEL``    (provider's model id)

The key is held only inside the HTTP client headers: it is never logged,
returned by the API, or included in exceptions.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"

# OpenAI-compatible endpoints (endpoint addresses, not model parameters).
PROVIDERS: dict[str, str] = {
    "cerebras": "https://api.cerebras.ai/v1",
    "nvidia": "https://integrate.api.nvidia.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "sambanova": "https://api.sambanova.ai/v1",
    "together": "https://api.together.xyz/v1",
}

# Plain-language diagnosis per HTTP status (no provider body: it can echo requests).
_HTTP_HINT = {
    401: "the API key was rejected (check KERBIQ_COPILOT_API_KEY)",
    403: "the key is not allowed to use this model",
    404: "the model id was not found at this provider (check KERBIQ_COPILOT_MODEL)",
    413: "the request was too large for this provider",
    429: "the provider's rate limit was reached (free tier); wait a minute",
}


class LLMError(RuntimeError):
    """Provider returned an error or an unusable response."""


class LLMTimeout(LLMError):
    """Provider did not answer within the configured timeout."""


@dataclass
class ToolCall:
    """One function call requested by the model (arguments are raw JSON text)."""

    id: str
    name: str
    arguments: str


@dataclass
class LLMReply:
    """Assistant turn: free text and/or tool calls."""

    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLMClient(Protocol):
    """Anything that can complete a chat with tools (real provider or test script)."""

    model: str

    async def complete(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None
    ) -> LLMReply: ...


def _parse_reply(data: dict[str, Any]) -> LLMReply:
    try:
        msg = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("Provider response had no message") from exc
    calls = [
        ToolCall(
            id=str(c.get("id") or f"call_{i}"),
            name=str(c["function"]["name"]),
            arguments=str(c["function"].get("arguments") or "{}"),
        )
        for i, c in enumerate(msg.get("tool_calls") or [])
        if c.get("function", {}).get("name")
    ]
    return LLMReply(content=str(msg.get("content") or ""), tool_calls=calls)


class OpenAICompatClient:
    """Minimal async client for an OpenAI-compatible chat completions endpoint."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout_s: float = 60.0,
        max_tokens: int = 2048,
        temperature: float = 0.2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._http = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {api_key}", "X-Title": "KerbIQ Copilot"},
            timeout=timeout_s,
            transport=transport,
        )

    @property
    def provider_host(self) -> str:
        """Host name only (safe to show in the UI)."""
        return urlparse(self.base_url).hostname or "unknown"

    async def complete(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None
    ) -> LLMReply:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self._max_tokens,
            "temperature": self._temperature,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        try:
            r = await self._http.post("/chat/completions", json=body)
        except httpx.TimeoutException as exc:
            raise LLMTimeout("The model provider timed out") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Could not reach the model provider ({type(exc).__name__})") from exc
        if r.status_code >= 400:
            # Provider error bodies can echo request details; keep only the status.
            hint = _HTTP_HINT.get(r.status_code, "the provider rejected the request")
            raise LLMError(f"Model provider returned HTTP {r.status_code}: {hint}")
        try:
            return _parse_reply(r.json())
        except json.JSONDecodeError as exc:
            raise LLMError("Provider response was not JSON") from exc

    async def aclose(self) -> None:
        await self._http.aclose()


def client_from_env(
    *, timeout_s: float, max_tokens: int, temperature: float
) -> OpenAICompatClient | None:
    """Build the provider client from environment variables, or None if not configured."""
    key = os.environ.get("KERBIQ_COPILOT_API_KEY", "").strip()
    model = os.environ.get("KERBIQ_COPILOT_MODEL", "").strip()
    if not key or not model:
        return None
    base = os.environ.get("KERBIQ_COPILOT_BASE_URL", "").strip()
    if not base:
        provider = os.environ.get("KERBIQ_COPILOT_PROVIDER", "").strip().lower()
        if provider and provider not in PROVIDERS:
            known = ", ".join(sorted(PROVIDERS))
            raise ValueError(f"Unknown KERBIQ_COPILOT_PROVIDER {provider!r}; use one of: {known}")
        base = PROVIDERS.get(provider, DEFAULT_BASE_URL)
    return OpenAICompatClient(
        api_key=key,
        model=model,
        base_url=base,
        timeout_s=timeout_s,
        max_tokens=max_tokens,
        temperature=temperature,
    )
