"""Structured JSON logging with automatic PII scrubbing and OTel trace correlation."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent.observability.pii_scrubber import scrub_dict, scrub_pii
from agent.observability.tracing import get_current_trace_context

_STANDARD_RECORD_KEYS: frozenset[str] = frozenset(
    {
        "agent_name",
        "event_type",
        "intent",
        "outcome",
        "latency_ms",
        "session_id",
        "tool_name",
        "intent_matched",
        "tools_invoked",
    }
)


class JsonLogFormatter(logging.Formatter):
    """Logging formatter emitting single-line PII-scrubbed JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        trace_id, span_id = get_current_trace_context()

        # Allow explicit trace_id/span_id overrides on the log record when outside a span.
        record_trace_id = getattr(record, "trace_id", None) or trace_id
        record_span_id = getattr(record, "span_id", None) or span_id

        raw_message = record.getMessage()
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_pii(raw_message),
            "trace_id": record_trace_id,
            "span_id": record_span_id,
            "agent_name": getattr(record, "agent_name", None),
            "event_type": getattr(record, "event_type", "log"),
            "intent": getattr(record, "intent", None),
            "outcome": getattr(record, "outcome", None),
            "latency_ms": getattr(record, "latency_ms", None),
        }

        for extra_key in _STANDARD_RECORD_KEYS:
            if extra_key not in payload and hasattr(record, extra_key):
                payload[extra_key] = scrub_dict(getattr(record, extra_key))

        if record.exc_info:
            payload["exception"] = scrub_pii(self.formatException(record.exc_info))

        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(
    level: str | None = None,
    log_file: Path | str | None = None,
    logger_name: str = "cloud_ops_agent",
) -> logging.Logger:
    """Configure structured JSON logging for the Cloud Ops Multi-Agent.

    Args:
        level: Log level string (e.g., ``INFO``, ``DEBUG``). Defaults to
            ``CLOUD_OPS_LOG_LEVEL`` env var or ``INFO``.
        log_file: Optional path to a JSONL file inside ``.tmp/`` to persist logs.
        logger_name: Target logger namespace.

    Returns:
        Configured :class:`logging.Logger`.
    """
    resolved_level_name = (level or os.environ.get("CLOUD_OPS_LOG_LEVEL", "INFO")).upper()
    resolved_level = getattr(logging, resolved_level_name, logging.INFO)

    target_logger = logging.getLogger(logger_name)
    target_logger.setLevel(resolved_level)
    target_logger.propagate = False

    formatter = JsonLogFormatter()

    if not any(
        isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)
        for h in target_logger.handlers
    ):
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(resolved_level)
        stream_handler.setFormatter(formatter)
        target_logger.addHandler(stream_handler)

    if log_file is not None:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        resolved_str = str(log_path.resolve())
        if not any(
            isinstance(h, logging.FileHandler) and h.baseFilename == resolved_str
            for h in target_logger.handlers
        ):
            file_handler = logging.FileHandler(log_path, encoding="utf-8")
            file_handler.setLevel(resolved_level)
            file_handler.setFormatter(formatter)
            target_logger.addHandler(file_handler)

    return target_logger
