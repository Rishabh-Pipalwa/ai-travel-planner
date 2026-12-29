"""One span per LLM call and per tool call, and nothing breaks when no exporter is set."""
import json

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import telemetry
from app.agent.runtime import run_agent
from tests.conftest import FakeLLM
from tests.fixtures import FORECAST, GEOCODE_UDAIPUR, submit_call

_exporter = InMemorySpanExporter()


@pytest.fixture(scope="module", autouse=True)
def _in_memory_tracing():
    # The global provider can only be installed once per process; the module-level tracer in
    # app.telemetry is a proxy that picks it up.
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(_exporter))
    trace.set_tracer_provider(provider)
    yield


@pytest.fixture(autouse=True)
def _clear():
    _exporter.clear()


def test_configure_is_noop_without_endpoint():
    assert telemetry.configure_telemetry() is False


def test_spans_per_llm_and_tool_call(http_mock):
    http_mock.get(url__regex=r".*geocoding-api.*").respond(json=GEOCODE_UDAIPUR)
    http_mock.get(url__regex=r".*forecast.*").respond(json=FORECAST)
    llm = FakeLLM([
        ("tool", [("get_weather", json.dumps({"city": "Udaipur", "start_date": "2026-10-25",
                                              "end_date": "2026-10-27"}))]),
        ("tool", [submit_call()]),
    ])
    result = run_agent([{"role": "system", "content": "sys"},
                        {"role": "user", "content": "Plan Udaipur"}], llm)
    assert result.kind == "itinerary"

    spans = {s.name: s for s in _exporter.get_finished_spans()}
    llm_spans = [s for s in _exporter.get_finished_spans() if s.name == "llm.complete"]
    assert len(llm_spans) == 2
    assert llm_spans[0].attributes["llm.provider"] == "fake"
    assert list(llm_spans[0].attributes["llm.tool_calls"]) == ["get_weather"]
    assert spans["tool.get_weather"].attributes["tool.outcome"] == "ok"
    assert "tool.submit_itinerary" not in spans  # terminal tools are not data tools


def test_tool_failure_is_recorded_on_span(http_mock):
    http_mock.get(url__regex=r".*geocoding-api.*").respond(status_code=500)
    llm = FakeLLM([
        ("tool", [("get_weather", json.dumps({"city": "Nowhere", "start_date": "2026-10-25",
                                              "end_date": "2026-10-27"}))]),
        ("text", "Could not get the weather."),
    ])
    run_agent([{"role": "system", "content": "sys"}, {"role": "user", "content": "x"}], llm)
    tool_span = next(s for s in _exporter.get_finished_spans() if s.name == "tool.get_weather")
    assert tool_span.attributes["tool.outcome"] in ("error", "exception")
