"""Unit tests for PII scrubbing, OpenTelemetry tracing, JSON logging, and Intent-Outcome tracking."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from agent.observability.intent_tracker import IntentOutcomeTracker
from agent.observability.logging_setup import JsonLogFormatter, configure_logging
from agent.observability.pii_scrubber import scrub_dict, scrub_pii
from agent.observability.tracing import (
    get_current_trace_context,
    get_in_memory_exporter,
    traced_operation,
)


def test_scrub_pii_patterns_and_safe_preservations() -> None:
    fake_api = "".join(["A", "I", "z", "a"]) + "SyC9876543210abcdefghijkLMNOPQRS"
    fake_gh = "".join(["g", "h", "p", "_"]) + "abcdefghijklmnopqrstuvwxyz0123456789"
    fake_pem = (
        "-----BEGIN " + "".join(["P", "R", "I", "V", "A", "T", "E"]) + " KEY-----\n"
        "FAKEKEYDATA\n"
        "-----END " + "".join(["P", "R", "I", "V", "A", "T", "E"]) + " KEY-----"
    )
    raw = (
        f"User: ops.lead@acme-cloud.example | SA: cloud-ops-readonly-sa@acme-prod-core.iam.gserviceaccount.com | "
        f"Phone: +1-415-555-0188 | IP: 192.168.10.42 | SSN: 123-45-6789 | "
        f"API: {fake_api} | Token: {fake_gh} | Auth: Bearer tok_abc123.xyz | "
        f"Org: 123456789012 | Date: 2026-12-21 | {fake_pem}"
    )

    strict = scrub_pii(raw, preserve_service_accounts=False)
    assert "ops.lead@acme-cloud.example" not in strict
    assert "cloud-ops-readonly-sa@acme-prod-core.iam.gserviceaccount.com" not in strict
    assert "[REDACTED_EMAIL]" in strict
    assert "[REDACTED_PHONE]" in strict
    assert "[REDACTED_IP]" in strict
    assert "[REDACTED_SSN]" in strict
    assert "[REDACTED_API_KEY]" in strict
    assert "[REDACTED_TOKEN]" in strict
    assert "[REDACTED_PRIVATE_KEY]" in strict
    # Org ID and ISO date must not be false-positived.
    assert "123456789012" in strict
    assert "2026-12-21" in strict

    keep_sa = scrub_pii(raw, preserve_service_accounts=True)
    assert "cloud-ops-readonly-sa@acme-prod-core.iam.gserviceaccount.com" in keep_sa
    assert "ops.lead@acme-cloud.example" not in keep_sa


def test_scrub_dict_redacts_sensitive_keys_and_nested_values() -> None:
    payload = {
        "api_key": "plaintext-value",
        "private_key_id": "abcdef0123456789abcdef",
        "nested": {
            "owner": "dev@acme-cloud.example",
            "endpoints": ["10.20.30.40", "acme-prod-core"],
        },
    }
    cleaned = scrub_dict(payload)
    assert cleaned["api_key"] == "[REDACTED_API_KEY]"
    assert cleaned["private_key_id"] == "[REDACTED_PRIVATE_KEY_ID]"
    assert cleaned["nested"]["owner"] == "[REDACTED_EMAIL]"
    assert cleaned["nested"]["endpoints"] == ["[REDACTED_IP]", "acme-prod-core"]


def test_traced_operation_records_scrubbed_spans_and_errors() -> None:
    exporter = get_in_memory_exporter()
    with traced_operation(
        "test.scrubbed_span",
        attributes={"user.email": "sre@acme-cloud.example", "gcp.org_id": "123456789012"},
    ):
        trace_id, span_id = get_current_trace_context()
        assert len(trace_id) == 32 and trace_id != "0" * 32
        assert len(span_id) == 16 and span_id != "0" * 16

    spans = exporter.get_finished_spans()
    span = next(s for s in reversed(spans) if s.name == "test.scrubbed_span")
    assert span.attributes["user.email"] == "[REDACTED_EMAIL]"
    assert span.attributes["gcp.org_id"] == "123456789012"

    with pytest.raises(RuntimeError, match="boom"):
        with traced_operation("test.error_span"):
            raise RuntimeError("boom for ops@acme-cloud.example")

    err_span = next(s for s in reversed(exporter.get_finished_spans()) if s.name == "test.error_span")
    assert err_span.status.status_code.name == "ERROR"
    assert "ops@acme-cloud.example" not in (err_span.status.description or "")


def test_json_log_formatter_and_file_logging(workspace_tmp_dir: Path) -> None:
    log_path = workspace_tmp_dir / "test_agent.jsonl"
    logger = configure_logging(level="INFO", log_file=log_path, logger_name="cloud_ops_agent.test_obs")

    with traced_operation("test.log_correlation"):
        expected_trace_id, _ = get_current_trace_context()
        logger.info(
            "Notified ops.admin@acme-cloud.example at 10.9.8.7",
            extra={
                "agent_name": "cloud_ops_coordinator",
                "event_type": "unit_test",
                "intent": "health_monitoring",
                "outcome": "success",
            },
        )

    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) >= 1
    parsed = json.loads(lines[-1])
    assert parsed["trace_id"] == expected_trace_id
    assert parsed["agent_name"] == "cloud_ops_coordinator"
    assert parsed["intent"] == "health_monitoring"
    assert "[REDACTED_EMAIL]" in parsed["message"]
    assert "[REDACTED_IP]" in parsed["message"]

    formatter = JsonLogFormatter()
    rec = logging.LogRecord("x", logging.INFO, "f.py", 1, "plain message", (), None)
    assert json.loads(formatter.format(rec))["message"] == "plain message"


@pytest.mark.parametrize(
    ("prompt", "expected_intent"),
    [
        ("Generate the monthly executive PPTX deck", "monthly_report"),
        ("請產生 2026-12 月報簡報", "monthly_report"),
        ("What read-only IAM roles should I bind?", "iam_advisory"),
        ("請推薦唯讀服務帳號權限", "iam_advisory"),
        ("Audit past EOS and deprecated databases", "eos_audit"),
        ("检查即将停止支持的资源", "eos_audit"),
        ("Compile today's daily ops digest", "daily_digest"),
        ("Check GCP service health incidents", "health_monitoring"),
        ("Show FinOps cost savings recommendations", "optimization_review"),
        ("Scan all resources across the GCP org", "org_resource_scan"),
        ("Hello there", "general_ops"),
    ],
)
def test_intent_classification_multilingual(prompt: str, expected_intent: str) -> None:
    assert IntentOutcomeTracker.classify_intent(prompt) == expected_intent


def test_intent_outcome_tracker_audit_persistence(workspace_tmp_dir: Path) -> None:
    audit_path = workspace_tmp_dir / "intent_audit.jsonl"
    tracker = IntentOutcomeTracker(audit_log_path=audit_path)

    tracker.start_turn("sess-1", "Check GCP service health status")
    tracker.record_tool_call("sess-1", "check_gcp_service_health", "success")
    rec1 = tracker.finish_turn("sess-1")
    assert rec1.intent_matched is True
    assert rec1.outcome_status == "success"

    tracker.start_turn("sess-2", "Generate monthly PPTX report")
    tracker.record_tool_call("sess-2", "generate_monthly_executive_pptx", "pending_hitl")
    rec2 = tracker.finish_turn("sess-2")
    assert rec2.intent_matched is True
    assert rec2.outcome_status == "blocked_hitl"

    tracker.start_turn("sess-3", "Check GCP service health status")
    tracker.record_tool_call("sess-3", "check_gcp_service_health", "guided_error")
    rec3 = tracker.finish_turn("sess-3")
    assert rec3.intent_matched is False
    assert rec3.outcome_status == "error"

    lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 3
    assert len(tracker.recent_records) == 3
