"""The agent loop: think -> act -> observe, bounded by steps and wall-clock, fully traced.

The model finishes a run by calling one of two terminal tools:
  submit_itinerary(itinerary, reply)  -> validated against schemas.Itinerary
  ask_user(question)                  -> we need more information
Plain-text replies without a tool call are accepted as a fallback reply.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import ValidationError

from app.agent.llm import ChatClient, MalformedToolCall, Usage
from app.agent.sanitize import tool_result_to_prompt
from app.agent.tools import DATA_TOOLS, ToolError, ToolSpec
from app.config import settings
from app.logging import get_logger
from app.schemas import Itinerary
from app.telemetry import tool_duration, tracer

log = get_logger(__name__)

def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Dereference local $ref/$defs: several providers (Groq included) reject JSON pointers."""
    defs = schema.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                name = node["$ref"].rsplit("/", 1)[-1]
                merged = {**defs[name], **{k: v for k, v in node.items() if k != "$ref"}}
                return walk(merged)
            # Drop "$defs" and pydantic's string "title" metadata, but keep a *property*
            # named title (its value is a dict), e.g. DayPlan.title.
            return {k: walk(v) for k, v in node.items()
                    if k != "$defs" and not (k == "title" and isinstance(v, str))}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


_ITINERARY_SCHEMA = inline_refs(Itinerary.model_json_schema())

SUBMIT_TOOL = {"type": "function", "function": {
    "name": "submit_itinerary",
    "description": "Finish the run by submitting the complete structured itinerary plus a short "
                   "reply for the user (2-4 sentences).",
    "parameters": {"type": "object", "properties": {
        "itinerary": _ITINERARY_SCHEMA,
        "reply": {"type": "string"}},
        "required": ["itinerary", "reply"]}}}

ASK_TOOL = {"type": "function", "function": {
    "name": "ask_user",
    "description": "Finish the run by asking the user one question needed before planning.",
    "parameters": {"type": "object", "properties": {"question": {"type": "string"}},
                   "required": ["question"]}}}


@dataclass
class AgentResult:
    kind: Literal["itinerary", "needs_info", "reply", "error"]
    reply: str
    itinerary: Itinerary | None = None
    usage: Usage = field(default_factory=Usage)
    steps: int = 0
    trace: list[dict[str, Any]] = field(default_factory=list)
    provider: str | None = None
    model: str | None = None
    error: str | None = None


class AgentTimeout(Exception):
    pass


def run_agent(messages: list[dict[str, Any]], llm: ChatClient,
              tools: list[ToolSpec] | None = None, max_steps: int | None = None,
              timeout_s: float | None = None,
              on_event: Callable[[AgentResult], None] | None = None) -> AgentResult:
    """`messages` must start with the system prompt and end with the latest user message.
    `on_event` is called after every trace event with the in-progress result (for live UI)."""
    tools = DATA_TOOLS if tools is None else tools
    tool_map = {t.name: t for t in tools}
    tool_schemas = [t.to_openai() for t in tools] + [SUBMIT_TOOL, ASK_TOOL]
    max_steps = max_steps or settings.agent_max_steps
    deadline = time.monotonic() + (timeout_s or settings.agent_timeout_seconds)
    result = AgentResult(kind="error", reply="")
    malformed_retries = 0

    def trace(event: str, **data: Any) -> None:
        result.trace.append({"t": round(time.time(), 3), "event": event, **data})
        if on_event is not None:
            try:
                on_event(result)
            except Exception as e:  # progress reporting must never break the run
                log.warning("agent.on_event_failed", error=str(e))

    for step in range(1, max_steps + 1):
        if time.monotonic() > deadline:
            raise AgentTimeout(f"agent exceeded {settings.agent_timeout_seconds}s")
        result.steps = step
        t0 = time.perf_counter()
        with tracer.start_as_current_span("llm.complete", attributes={"agent.step": step}) as sp:
            try:
                resp = llm.complete(messages, tool_schemas, result.usage)
            except MalformedToolCall as e:
                sp.record_exception(e)
                malformed_retries += 1
                trace("llm.malformed_tool_call", error=str(e)[:300])
                if malformed_retries >= 3:
                    raise
                messages.append({"role": "user", "content":
                                 "Your last tool call had invalid JSON arguments. Try again."})
                continue
            sp.set_attribute("llm.provider", resp.provider)
            sp.set_attribute("llm.model", resp.model)
            sp.set_attribute("llm.tool_calls", [c.name for c in resp.tool_calls])
        result.provider, result.model = resp.provider, resp.model
        trace("llm.response", ms=round((time.perf_counter() - t0) * 1000),
              tool_calls=[c.name for c in resp.tool_calls], has_text=bool(resp.content))

        entry: dict[str, Any] = {"role": "assistant", "content": resp.content or ""}
        if resp.tool_calls:
            entry["tool_calls"] = [c.to_message_entry() for c in resp.tool_calls]
        messages.append(entry)

        if not resp.tool_calls:
            result.kind, result.reply = "reply", resp.content.strip() or "(no reply)"
            return result

        for call in resp.tool_calls:
            try:
                args = json.loads(call.arguments or "{}")
                if not isinstance(args, dict):
                    raise ValueError("arguments must be a JSON object")
            except ValueError as e:
                _tool_msg(messages, call.id, {"error": f"invalid JSON arguments: {e}"})
                trace("tool.bad_args", tool=call.name)
                continue

            if call.name == "ask_user":
                question = str(args.get("question", "")).strip()
                _tool_msg(messages, call.id, {"ok": True})
                result.kind, result.reply = "needs_info", question or "Could you share more details?"
                trace("terminal.ask_user")
                return result

            if call.name == "submit_itinerary":
                try:
                    itinerary = Itinerary.model_validate(args.get("itinerary"))
                except ValidationError as e:
                    errors = [f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                              for err in e.errors()[:8]]
                    _tool_msg(messages, call.id, {"error": "itinerary rejected", "details": errors})
                    trace("terminal.submit_rejected", errors=errors)
                    continue
                _tool_msg(messages, call.id, {"ok": True})
                result.kind, result.itinerary = "itinerary", itinerary
                result.reply = str(args.get("reply", "")).strip() or itinerary.summary
                trace("terminal.submit_ok", days=len(itinerary.days))
                return result

            spec = tool_map.get(call.name)
            if spec is None:
                _tool_msg(messages, call.id, {"error": f"unknown tool {call.name}"})
                trace("tool.unknown", tool=call.name)
                continue
            t1 = time.perf_counter()
            outcome = "ok"
            with tracer.start_as_current_span(f"tool.{call.name}",
                                              attributes={"tool.name": call.name}) as sp:
                try:
                    payload = spec.fn(**args)
                    trace("tool.ok", tool=call.name,
                          ms=round((time.perf_counter() - t1) * 1000))
                except ToolError as e:
                    outcome, payload = "error", {"error": str(e)}
                    trace("tool.error", tool=call.name, error=str(e)[:300])
                except TypeError as e:  # wrong/missing argument names
                    outcome, payload = "bad_arguments", {"error": f"bad arguments: {e}"}
                    trace("tool.error", tool=call.name, error=str(e)[:300])
                except Exception as e:  # network/provider failure: let the model adapt
                    outcome = "exception"
                    payload = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
                    sp.record_exception(e)
                    trace("tool.exception", tool=call.name, error=str(e)[:300])
                    log.warning("tool.exception", tool=call.name, error=str(e))
                sp.set_attribute("tool.outcome", outcome)
                tool_duration.record((time.perf_counter() - t1) * 1000,
                                     {"tool.name": call.name, "tool.outcome": outcome})
            _tool_msg(messages, call.id, payload)

    result.kind = "error"
    result.error = f"step limit {max_steps} reached without a final answer"
    result.reply = "I could not finish planning this request. Please try a simpler request."
    trace("terminal.step_limit")
    return result


def _tool_msg(messages: list[dict[str, Any]], call_id: str, payload: Any) -> None:
    messages.append({"role": "tool", "tool_call_id": call_id,
                     "content": tool_result_to_prompt(payload)})
