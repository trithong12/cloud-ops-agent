"""OpenTelemetry tracing setup and PII-safe span context manager."""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Span, Status, StatusCode, Tracer

from agent.observability.pii_scrubber import scrub_dict, scrub_pii

logger = logging.getLogger(__name__)

_TRACER_PROVIDER: TracerProvider | None = None
_IN_MEMORY_EXPORTER: InMemorySpanExporter | None = None


def init_tracing(
    service_name: str = "cloud-ops-agent",
    otlp_endpoint: str | None = None,
    enable_console: bool = False,
) -> TracerProvider:
    """Initialize OpenTelemetry TracerProvider with in-memory and optional OTLP/console export.

    Args:
        service_name: Logical OTel ``service.name`` resource attribute.
        otlp_endpoint: Optional OTLP HTTP/gRPC endpoint URL. Falls back to
            ``OTEL_EXPORTER_OTLP_ENDPOINT``.
        enable_console: When ``True`` (or ``OTEL_CONSOLE_EXPORT=true``), attaches a
            :class:`ConsoleSpanExporter`.

    Returns:
        The configured :class:`TracerProvider`.
    """
    global _TRACER_PROVIDER, _IN_MEMORY_EXPORTER

    if _TRACER_PROVIDER is not None:
        return _TRACER_PROVIDER

    resource = Resource.create(
        {
            "service.name": service_name,
            "service.version": "0.1.0",
            "cloud.provider": "gcp",
        }
    )
    provider = TracerProvider(resource=resource)

    # Always attach an in-memory exporter for deterministic verification and demos.
    memory_exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(memory_exporter))
    _IN_MEMORY_EXPORTER = memory_exporter

    resolved_endpoint = otlp_endpoint or os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if resolved_endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            otlp_exporter = OTLPSpanExporter(endpoint=resolved_endpoint)
            provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
        except Exception as exc:  # pragma: no cover - optional network exporter
            logger.warning("OTLP exporter initialization skipped: %s", exc)

    console_flag = enable_console or (
        os.environ.get("OTEL_CONSOLE_EXPORT", "").strip().lower() in {"1", "true", "yes"}
    )
    if console_flag:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    _TRACER_PROVIDER = provider
    return provider


def get_tracer(name: str = "cloud_ops_agent") -> Tracer:
    """Return an OpenTelemetry tracer, lazily initializing the provider if needed."""
    if _TRACER_PROVIDER is None:
        init_tracing()
    return trace.get_tracer(name)


def get_in_memory_exporter() -> InMemorySpanExporter:
    """Return the shared in-memory span exporter for diagnostics and tests."""
    if _IN_MEMORY_EXPORTER is None:
        init_tracing()
    assert _IN_MEMORY_EXPORTER is not None
    return _IN_MEMORY_EXPORTER


def get_current_trace_context() -> tuple[str, str]:
    """Return the active OpenTelemetry ``(trace_id_hex, span_id_hex)`` pair.

    Returns zero-filled placeholders when no active recording span exists.
    """
    span = trace.get_current_span()
    if span is None:
        return ("0" * 32, "0" * 16)
    ctx = span.get_span_context()
    if not ctx or not ctx.is_valid:
        return ("0" * 32, "0" * 16)
    return (f"{ctx.trace_id:032x}", f"{ctx.span_id:016x}")


def _to_otel_attribute_value(value: Any) -> str | bool | int | float | list[str]:
    """Convert an arbitrary Python value to an OTel-compatible PII-scrubbed primitive."""
    cleaned = scrub_dict(value)
    if isinstance(cleaned, (bool, int, float)):
        return cleaned
    if isinstance(cleaned, str):
        return cleaned
    if isinstance(cleaned, (list, tuple)):
        return [scrub_pii(str(item)) for item in cleaned]
    return scrub_pii(str(cleaned))


@contextmanager
def traced_operation(
    name: str,
    attributes: dict[str, Any] | None = None,
    tracer_name: str = "cloud_ops_agent",
) -> Iterator[Span]:
    """Execute a code block inside a PII-scrubbed OpenTelemetry span.

    Args:
        name: Span name (e.g., ``tool.scan_gcp_org_resources``).
        attributes: Optional key-value attributes; all values are scrubbed for PII.
        tracer_name: Logical instrumentation scope name.

    Yields:
        The active OpenTelemetry :class:`Span`.
    """
    tracer = get_tracer(tracer_name)
    with tracer.start_as_current_span(
        name,
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        if attributes:
            for key, raw_val in attributes.items():
                if raw_val is not None:
                    span.set_attribute(key, _to_otel_attribute_value(raw_val))
        try:
            yield span
        except Exception as exc:
            scrubbed_msg = scrub_pii(str(exc))
            span.add_event(
                "exception",
                {
                    "exception.type": type(exc).__name__,
                    "exception.message": scrubbed_msg,
                },
            )
            span.set_status(
                Status(StatusCode.ERROR, f"{type(exc).__name__}: {scrubbed_msg}")
            )
            raise
