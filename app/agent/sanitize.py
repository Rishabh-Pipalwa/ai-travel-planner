"""Treat everything that comes back from external APIs as untrusted data.

Tool results are truncated to a hard size cap and any instruction-like phrases that
could steer the model are neutralised before they enter the prompt.
"""
from __future__ import annotations

import json
import re
from typing import Any

from app.config import settings

# Phrases that have no business appearing in a place name or weather record.
_INJECTION = re.compile(
    r"(ignore (all |the )?(previous|above|prior) instructions|you are now|system prompt|"
    r"as an ai|disregard|new instructions?:|assistant:|<\|im_start\|>|<\|system\|>)",
    re.IGNORECASE,
)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value: str, max_len: int = 500) -> str:
    value = _CONTROL.sub("", value)
    value = _INJECTION.sub("[removed]", value)
    return value[:max_len]


def clean_value(value: Any, depth: int = 0) -> Any:
    if depth > 6:
        return None
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, dict):
        return {str(k)[:80]: clean_value(v, depth + 1) for k, v in list(value.items())[:60]}
    if isinstance(value, list):
        return [clean_value(v, depth + 1) for v in value[:60]]
    return value


def tool_result_to_prompt(result: Any) -> str:
    """Serialise a tool result for the model, bounded in size and marked as data."""
    text = json.dumps(clean_value(result), ensure_ascii=False)
    limit = settings.max_tool_result_chars
    if len(text) > limit:
        text = text[:limit] + '..."[truncated]"'
    return text
