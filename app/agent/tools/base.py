"""Tool registry: a tool is a function plus the JSON schema the model reads."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]

    def to_openai(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                 "parameters": self.parameters}}


class ToolError(Exception):
    """Recoverable tool failure: the message is sent back to the model."""


_http: httpx.Client | None = None


def http() -> httpx.Client:
    global _http
    if _http is None:
        _http = httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0),
                             headers={"User-Agent": settings.http_user_agent},
                             follow_redirects=True)
    return _http


def set_http(client: httpx.Client | None) -> None:
    """Tests inject a mocked client."""
    global _http
    _http = client
