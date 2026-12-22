"""Observability package: PII scrubbing, JSON logging, OTel tracing, and intent auditing."""

from agent.observability.intent_tracker import (
    INTENT_EXPECTED_TOOLS,
    IntentOutcomeTracker,
    intent_tracker,
)
from agent.observability.logging_setup import JsonLogFormatter, configure_logging
from agent.observability.pii_scrubber import scrub_dict, scrub_pii
from agent.observability.tracing import (
    get_current_trace_context,
    get_in_memory_exporter,
    get_tracer,
    init_tracing,
    traced_operation,
)

__all__ = [
    "INTENT_EXPECTED_TOOLS",
    "IntentOutcomeTracker",
    "JsonLogFormatter",
    "configure_logging",
    "get_current_trace_context",
    "get_in_memory_exporter",
    "get_tracer",
    "init_tracing",
    "intent_tracker",
    "scrub_dict",
    "scrub_pii",
    "traced_operation",
]
