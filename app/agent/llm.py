"""Provider-agnostic chat client with automatic fallback and usage accounting.

Any OpenAI-compatible endpoint works (Groq, OpenAI, Gemini's compat layer, Ollama).
The primary is tried first; on rate-limit, server or connection errors after the SDK's own
retries, the same request goes to the fallback provider if one is configured.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    BadRequestError,
    OpenAI,
    RateLimitError,
)

from app.config import settings
from app.logging import get_logger
from app.telemetry import llm_calls, llm_duration, llm_tokens, tracer

log = get_logger(__name__)


@dataclass
class Provider:
    name: str
    base_url: str
    api_key: str
    model: str
    cost_in: float  # USD per 1k input tokens
    cost_out: float

    def client(self) -> OpenAI:
        # Retries honour Retry-After, so a token-per-minute 429 waits for the window to reset.
        return OpenAI(base_url=self.base_url, api_key=self.api_key, max_retries=6, timeout=60)


@dataclass
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    calls: int = 0
    providers: list[str] = field(default_factory=list)

    def add(self, provider: Provider, tokens_in: int, tokens_out: int) -> None:
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        self.cost_usd += tokens_in / 1000 * provider.cost_in + tokens_out / 1000 * provider.cost_out
        self.calls += 1
        if provider.name not in self.providers:
            self.providers.append(provider.name)


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON string from the model
    # Provider-specific fields that must be echoed back verbatim when the call is replayed
    # in history (e.g. Gemini's extra_content.google.thought_signature).
    extra: dict[str, Any] = field(default_factory=dict)

    def to_message_entry(self) -> dict[str, Any]:
        return {**self.extra, "id": self.id, "type": "function",
                "function": {"name": self.name, "arguments": self.arguments}}


@dataclass
class ChatResponse:
    content: str
    tool_calls: list[ToolCall]
    provider: str
    model: str


class ChatClient(Protocol):
    """Interface the runtime depends on; tests and evals inject a fake."""

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]],
                 usage: Usage) -> ChatResponse: ...


class LLMUnavailable(RuntimeError):
    pass


class MalformedToolCall(RuntimeError):
    pass


class OpenAICompatClient:
    def __init__(self, providers: list[Provider] | None = None, temperature: float = 0.2) -> None:
        self.providers = providers or providers_from_settings()
        if not self.providers:
            raise LLMUnavailable("no LLM provider configured (set LLM_PRIMARY_API_KEY)")
        self.temperature = temperature
        self._clients = {p.name: p.client() for p in self.providers}

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]],
                 usage: Usage) -> ChatResponse:
        last_exc: Exception | None = None
        for provider in self.providers:
            try:
                return self._call(provider, messages, tools, usage)
            except (RateLimitError, APIConnectionError, APITimeoutError) as e:
                last_exc = e
                log.warning("llm.provider_unavailable", provider=provider.name, error=str(e))
            except APIStatusError as e:
                if e.status_code >= 500:
                    last_exc = e
                    log.warning("llm.provider_5xx", provider=provider.name, status=e.status_code)
                    continue
                raise
        raise LLMUnavailable(f"all providers failed: {last_exc}")

    def _call(self, provider: Provider, messages, tools, usage: Usage) -> ChatResponse:
        attrs = {"llm.provider": provider.name, "llm.model": provider.model,
                 "llm.messages": len(messages), "llm.tools": len(tools or [])}
        t0 = time.perf_counter()
        with tracer.start_as_current_span("llm.request", attributes=attrs) as span:
            try:
                resp = self._clients[provider.name].chat.completions.create(
                    model=provider.model, messages=messages, tools=tools or None,
                    tool_choice="auto" if tools else None, temperature=self.temperature)
            except BadRequestError as e:
                span.record_exception(e)
                llm_calls.add(1, {**attrs, "outcome": "bad_request"})
                # Groq returns 400 'tool_use_failed' when the model emits an invalid tool call.
                if "tool_use_failed" in str(e):
                    raise MalformedToolCall(str(e)) from e
                raise  # anything else (bad schema, bad params) is our bug: surface it
            except Exception as e:
                span.record_exception(e)
                llm_calls.add(1, {**attrs, "outcome": type(e).__name__})
                raise
            finally:
                llm_duration.record((time.perf_counter() - t0) * 1000, attrs)
            if resp.usage:
                tin, tout = resp.usage.prompt_tokens or 0, resp.usage.completion_tokens or 0
                usage.add(provider, tin, tout)
                span.set_attribute("llm.tokens_in", tin)
                span.set_attribute("llm.tokens_out", tout)
                llm_tokens.add(tin, {**attrs, "direction": "in"})
                llm_tokens.add(tout, {**attrs, "direction": "out"})
            msg = resp.choices[0].message
            calls = [ToolCall(id=c.id, name=c.function.name,
                              arguments=c.function.arguments or "{}",
                              extra=dict(c.model_extra or {}))
                     for c in (msg.tool_calls or [])]
            span.set_attribute("llm.tool_calls", [c.name for c in calls])
            llm_calls.add(1, {**attrs, "outcome": "ok"})
            return ChatResponse(content=msg.content or "", tool_calls=calls,
                                provider=provider.name, model=provider.model)


def providers_from_settings() -> list[Provider]:
    out: list[Provider] = []
    if settings.llm_primary_api_key:
        out.append(Provider("primary", settings.llm_primary_base_url, settings.llm_primary_api_key,
                            settings.llm_primary_model, settings.llm_primary_cost_per_1k_in,
                            settings.llm_primary_cost_per_1k_out))
    if settings.llm_fallback_api_key and settings.llm_fallback_base_url:
        out.append(Provider("fallback", settings.llm_fallback_base_url,
                            settings.llm_fallback_api_key, settings.llm_fallback_model,
                            settings.llm_fallback_cost_per_1k_in,
                            settings.llm_fallback_cost_per_1k_out))
    return out
