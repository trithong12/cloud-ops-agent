"""Intent-to-Outcome verification tracker with JSONL audit persistence and OTel linkage."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from opentelemetry import trace

from agent.observability.pii_scrubber import scrub_dict, scrub_pii
from agent.observability.tracing import get_current_trace_context
from agent.schemas import IntentOutcomeRecord

logger = logging.getLogger("cloud_ops_agent.intent_tracker")

IntentCategory = Literal[
    "health_monitoring",
    "org_resource_scan",
    "iam_advisory",
    "daily_digest",
    "monthly_report",
    "eos_audit",
    "optimization_review",
    "general_ops",
]

RawOutcomeStatus = Literal[
    "success",
    "guided_error",
    "blocked_by_guardrail",
    "pending_hitl",
    "partial",
]

# Expected tools or sub-agent actions that satisfy each classified user intent.
INTENT_EXPECTED_TOOLS: dict[str, set[str]] = {
    "health_monitoring": {"check_gcp_service_health", "transfer_to_agent"},
    "org_resource_scan": {"scan_gcp_org_resources", "transfer_to_agent"},
    "iam_advisory": {"recommend_readonly_iam_roles", "transfer_to_agent"},
    "daily_digest": {
        "compile_daily_ops_digest",
        "get_gcp_new_features",
        "get_resource_optimizations",
        "get_maintenance_notices",
        "check_gcp_service_health",
        "transfer_to_agent",
    },
    "monthly_report": {
        "generate_monthly_executive_pptx",
        "get_internal_provisioning_tickets",
        "get_gcp_support_cases",
        "get_eos_resources_report",
        "transfer_to_agent",
    },
    "eos_audit": {"get_eos_resources_report", "scan_gcp_org_resources", "transfer_to_agent"},
    "optimization_review": {
        "get_resource_optimizations",
        "compile_daily_ops_digest",
        "transfer_to_agent",
    },
    "general_ops": set(),
}

# Ordered keyword rules supporting English, Traditional Chinese (zh-TW), and Simplified Chinese (zh-CN).
_INTENT_KEYWORD_RULES: list[tuple[IntentCategory, tuple[str, ...]]] = [
    (
        "monthly_report",
        (
            "monthly",
            "pptx",
            "ppt",
            "powerpoint",
            "executive report",
            "slide",
            "deck",
            "achievement report",
            "月報",
            "月报",
            "簡報",
            "简报",
            "月度報告",
            "月度报告",
        ),
    ),
    (
        "iam_advisory",
        (
            "iam",
            "read-only",
            "readonly",
            "least privilege",
            "least-privilege",
            "service account",
            "permission",
            "roles/",
            "權限",
            "权限",
            "唯讀",
            "只读",
            "服務帳號",
            "服务账号",
            "角色",
        ),
    ),
    (
        "eos_audit",
        (
            "eos",
            "end of support",
            "end-of-support",
            "deprecated",
            "deprecation",
            "past eos",
            "legacy version",
            "停止支援",
            "停止支持",
            "棄用",
            "弃用",
            "生命週期",
            "生命周期",
        ),
    ),
    (
        "daily_digest",
        (
            "daily",
            "digest",
            "briefing",
            "new feature",
            "release note",
            "maintenance notice",
            "日報",
            "日报",
            "每日摘要",
            "每日簡報",
            "每日简报",
            "新功能",
            "維護通知",
            "维护通知",
        ),
    ),
    (
        "health_monitoring",
        (
            "health",
            "incident",
            "outage",
            "service status",
            "degraded",
            "replication lag",
            "服務健康",
            "服务健康",
            "健康狀態",
            "健康状态",
            "故障",
            "異常",
            "异常",
        ),
    ),
    (
        "optimization_review",
        (
            "optimiz",
            "finops",
            "cost",
            "saving",
            "rightsiz",
            "idle",
            "cud",
            "優化",
            "优化",
            "成本",
            "節省",
            "节省",
            "閒置",
            "闲置",
        ),
    ),
    (
        "org_resource_scan",
        (
            "scan",
            "inventory",
            "resource",
            "asset",
            "org",
            "project",
            "deep scan",
            "掃描",
            "扫描",
            "盤點",
            "盘点",
            "資源",
            "资源",
            "專案",
            "项目",
        ),
    ),
]


def _map_to_schema_outcome(
    raw_outcome: RawOutcomeStatus,
) -> Literal["success", "partial", "blocked_hitl", "error"]:
    if raw_outcome == "success":
        return "success"
    if raw_outcome == "partial":
        return "partial"
    if raw_outcome in {"blocked_by_guardrail", "pending_hitl"}:
        return "blocked_hitl"
    return "error"


@dataclass
class _ActiveTurn:
    session_id: str
    agent_name: str
    user_intent: IntentCategory
    started_monotonic: float = field(default_factory=time.perf_counter)
    tools_invoked: list[str] = field(default_factory=list)
    tool_outcomes: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


class IntentOutcomeTracker:
    """Classifies user intents, observes tool invocations, and audits intent-to-outcome parity."""

    def __init__(self, audit_log_path: Path | str = Path(".tmp/intent_outcome_audit.jsonl")) -> None:
        self.audit_log_path = Path(audit_log_path)
        self._active_turns: dict[str, _ActiveTurn] = {}
        self._recent_records: list[IntentOutcomeRecord] = []

    @staticmethod
    def classify_intent(user_text: str) -> IntentCategory:
        """Classify a natural-language Cloud Ops prompt into a canonical intent category."""
        lowered = (user_text or "").lower()
        for category, keywords in _INTENT_KEYWORD_RULES:
            if any(keyword in lowered for keyword in keywords):
                return category
        return "general_ops"

    def start_turn(
        self,
        session_id: str,
        user_text: str,
        agent_name: str = "cloud_ops_coordinator",
    ) -> IntentCategory:
        """Begin tracking an agent turn for a session."""
        intent = self.classify_intent(user_text)
        self._active_turns[session_id] = _ActiveTurn(
            session_id=session_id,
            agent_name=agent_name,
            user_intent=intent,
        )
        span = trace.get_current_span()
        if span and span.is_recording():
            span.set_attribute("cloud_ops.intent", intent)
            span.set_attribute("cloud_ops.session_id", scrub_pii(session_id))
            span.set_attribute("cloud_ops.agent_name", agent_name)
        return intent

    def record_tool_call(
        self,
        session_id: str,
        tool_name: str,
        outcome: RawOutcomeStatus = "success",
        note: str = "",
    ) -> None:
        """Record a tool execution against the active turn for ``session_id``."""
        turn = self._active_turns.get(session_id)
        if turn is None:
            turn = _ActiveTurn(
                session_id=session_id,
                agent_name="cloud_ops_coordinator",
                user_intent="general_ops",
            )
            self._active_turns[session_id] = turn

        if tool_name and tool_name not in turn.tools_invoked:
            turn.tools_invoked.append(tool_name)
        turn.tool_outcomes.append(outcome)
        if note:
            turn.notes.append(scrub_pii(note))

    def evaluate_intent_match(
        self,
        intent: str,
        tools_invoked: list[str],
        raw_outcome: RawOutcomeStatus,
    ) -> bool:
        """Determine whether the observed tool execution satisfied the classified intent."""
        if raw_outcome == "blocked_by_guardrail":
            return True  # Policy refusal intentionally prevented an unsafe action.
        if raw_outcome == "pending_hitl":
            return True  # HITL pause is the expected safe workflow step.
        if raw_outcome == "guided_error":
            return False

        expected = INTENT_EXPECTED_TOOLS.get(intent, set())
        if not expected:
            return raw_outcome == "success"
        return any(tool in expected for tool in tools_invoked)

    def finish_turn(
        self,
        session_id: str,
        raw_outcome: RawOutcomeStatus | None = None,
        agent_name: str | None = None,
        extra_note: str = "",
    ) -> IntentOutcomeRecord:
        """Finalize the active turn, emit telemetry, and append a scrubbed JSONL audit record."""
        turn = self._active_turns.pop(session_id, None)
        if turn is None:
            turn = _ActiveTurn(
                session_id=session_id,
                agent_name=agent_name or "cloud_ops_coordinator",
                user_intent="general_ops",
            )

        resolved_agent = agent_name or turn.agent_name
        latency_ms = round((time.perf_counter() - turn.started_monotonic) * 1000.0, 2)

        inferred_outcome: RawOutcomeStatus = raw_outcome or "success"
        if raw_outcome is None and turn.tool_outcomes:
            if "blocked_by_guardrail" in turn.tool_outcomes:
                inferred_outcome = "blocked_by_guardrail"
            elif "pending_hitl" in turn.tool_outcomes:
                inferred_outcome = "pending_hitl"
            elif "guided_error" in turn.tool_outcomes:
                inferred_outcome = "guided_error"

        matched = self.evaluate_intent_match(
            intent=turn.user_intent,
            tools_invoked=turn.tools_invoked,
            raw_outcome=inferred_outcome,
        )

        notes_parts = list(turn.notes)
        notes_parts.append(f"raw_outcome={inferred_outcome}")
        if extra_note:
            notes_parts.append(scrub_pii(extra_note))

        trace_id, _ = get_current_trace_context()
        record = IntentOutcomeRecord(
            trace_id=trace_id,
            session_id=scrub_pii(session_id),
            agent_name=resolved_agent,
            user_intent=turn.user_intent,
            outcome_status=_map_to_schema_outcome(inferred_outcome),
            intent_matched=matched,
            tools_invoked=list(turn.tools_invoked),
            latency_ms=latency_ms,
            notes="; ".join(notes_parts),
        )

        self._recent_records.append(record)
        self._emit_telemetry(record, inferred_outcome)
        self._append_audit_record(record, inferred_outcome)
        return record

    def _emit_telemetry(
        self,
        record: IntentOutcomeRecord,
        raw_outcome: RawOutcomeStatus,
    ) -> None:
        span = trace.get_current_span()
        if span and span.is_recording():
            span.set_attribute("cloud_ops.intent", record.user_intent)
            span.set_attribute("cloud_ops.outcome", raw_outcome)
            span.set_attribute("cloud_ops.outcome_status", record.outcome_status)
            span.set_attribute("cloud_ops.intent_matched", record.intent_matched)
            span.set_attribute("cloud_ops.tools_invoked", list(record.tools_invoked))
            span.set_attribute("cloud_ops.latency_ms", record.latency_ms)

        logger.info(
            "Intent-to-outcome verification recorded",
            extra={
                "agent_name": record.agent_name,
                "event_type": "intent_outcome",
                "intent": record.user_intent,
                "outcome": raw_outcome,
                "intent_matched": record.intent_matched,
                "tools_invoked": record.tools_invoked,
                "latency_ms": record.latency_ms,
                "session_id": record.session_id,
                "trace_id": record.trace_id,
            },
        )

    def _append_audit_record(
        self,
        record: IntentOutcomeRecord,
        raw_outcome: RawOutcomeStatus,
    ) -> None:
        self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        payload = scrub_dict(record.model_dump())
        payload["raw_outcome"] = raw_outcome
        payload["recorded_at"] = datetime.now(UTC).isoformat()
        with self.audit_log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")

    @property
    def recent_records(self) -> list[IntentOutcomeRecord]:
        """Return in-memory history of completed intent-to-outcome records."""
        return list(self._recent_records)


intent_tracker = IntentOutcomeTracker()
