"""OpenTelemetry tracing and metrics.

Everything here is a no-op unless OTEL_EXPORTER_OTLP_ENDPOINT is set: the agent code only
uses the OpenTelemetry *API* (tracer and meter handles), which falls back to no-op
implementations when no SDK provider has been installed. `configure_telemetry()` installs the
SDK and an OTLP/HTTP exporter when the endpoint is configured, so the same build runs with or
without a collector (Grafana Tempo/Mimir, Honeycomb, Jaeger, Datadog agent, ...).

Spans emitted:
  agent.run     one per agent run (app/services/trips.execute_run)
  llm.complete  one per model call made by the runtime loop
  llm.request   one per provider attempt inside a call (shows fallbacks)
  tool.<name>   one per data-tool call

Metrics emitted (same exporter):
  llm.calls (counter), llm.tokens (counter, attr direction=in|out),
  llm.duration_ms and tool.duration_ms (histograms), agent.runs (counter, attr status)
"""
from __future__ import annotations

from opentelemetry import metrics, trace

from app.config import settings
from app.logging import get_logger

log = get_logger(__name__)

SERVICE_NAME = "travel-planner"

tracer = trace.get_tracer(SERVICE_NAME)
meter = metrics.get_meter(SERVICE_NAME)

llm_calls = meter.create_counter("llm.calls", description="Model calls, by provider/outcome")
llm_tokens = meter.create_counter("llm.tokens", unit="token",
                                  description="Tokens by provider and direction")
llm_duration = meter.create_histogram("llm.duration_ms", unit="ms",
                                      description="Wall-clock time per model call")
tool_duration = meter.create_histogram("tool.duration_ms", unit="ms",
                                       description="Wall-clock time per tool call")
agent_runs = meter.create_counter("agent.runs", description="Finished agent runs, by status")

_configured = False


def configure_telemetry() -> bool:
    """Install the SDK + OTLP exporters if OTEL_EXPORTER_OTLP_ENDPOINT is set. Idempotent.
    Returns True when exporting is active."""
    global _configured
    if _configured:
        return True
    endpoint = settings.otel_exporter_otlp_endpoint.strip()
    if not endpoint:
        log.info("telemetry.disabled", reason="OTEL_EXPORTER_OTLP_ENDPOINT unset")
        return False

    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create({"service.name": settings.otel_service_name or SERVICE_NAME,
                                "deployment.environment": settings.app_env})
    base = endpoint.rstrip("/")
    tp = TracerProvider(resource=resource)
    tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{base}/v1/traces")))
    trace.set_tracer_provider(tp)
    reader = PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=f"{base}/v1/metrics"),
                                           export_interval_millis=15_000)
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[reader]))
    _configured = True
    log.info("telemetry.enabled", endpoint=base)
    return True


def shutdown_telemetry() -> None:
    """Flush pending spans/metrics (call on process exit)."""
    if not _configured:
        return
    for provider in (trace.get_tracer_provider(), metrics.get_meter_provider()):
        shutdown = getattr(provider, "shutdown", None)
        if shutdown is not None:
            try:
                shutdown()
            except Exception as e:  # noqa: BLE001 - exit path must not raise
                log.warning("telemetry.shutdown_failed", error=str(e))
