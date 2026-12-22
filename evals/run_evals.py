"""Automated Evaluation Harness for the Enterprise GCP Cloud Ops ADK Agent.

Runs all structured evaluation cases defined in ``evals/eval_cases.yaml`` in
deterministic ``mock`` mode (no live GCP credentials or API keys required),
scores all 5 production rubric pillars (95 total points), and exits with code 0
only when 100% of cases pass.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import shutil
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml

# Ensure repo root is importable when invoked as `python evals/run_evals.py`.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Keep Matplotlib font cache inside workspace .tmp/.
_MPL_CACHE = REPO_ROOT / ".tmp" / "matplotlib"
_MPL_CACHE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_MPL_CACHE.resolve()))
os.environ.setdefault("MPLBACKEND", "Agg")

from google.adk.agents import ParallelAgent, SequentialAgent  # noqa: E402
from google.adk.models import LlmRequest  # noqa: E402
from google.adk.tools.tool_confirmation import ToolConfirmation  # noqa: E402
from google.genai import types  # noqa: E402
from pptx import Presentation  # noqa: E402

from agent import app, root_agent  # noqa: E402
from agent.callbacks.guardrails import (  # noqa: E402
    before_model_guardrail,
    before_tool_guardrail,
)
from agent.config import AppSettings, load_secret_with_fallback  # noqa: E402
from agent.memory.async_memory import AsyncSqliteMemoryService  # noqa: E402
from agent.memory.compaction import (  # noqa: E402
    build_compaction_config,
    compact_conversation_events,
)
from agent.observability.intent_tracker import IntentOutcomeTracker  # noqa: E402
from agent.observability.logging_setup import JsonLogFormatter  # noqa: E402
from agent.observability.pii_scrubber import scrub_dict, scrub_pii  # noqa: E402
from agent.observability.tracing import (  # noqa: E402
    get_current_trace_context,
    get_in_memory_exporter,
    traced_operation,
)
from agent.reporting.tool import generate_monthly_executive_pptx  # noqa: E402
from agent.routing import model_router  # noqa: E402
from agent.schemas import (  # noqa: E402
    DailyDigestReport,
    GuidedErrorResponse,
    IamSetupPlan,
    OrgScanReport,
    ServiceHealthReport,
)
from agent.sub_agents.daily_digest import daily_ops_workflow  # noqa: E402
from agent.sub_agents.monthly_report import monthly_report_pipeline  # noqa: E402
from agent.tools.daily_digest_tools import compile_daily_ops_digest  # noqa: E402
from agent.tools.health_tools import check_gcp_service_health  # noqa: E402
from agent.tools.monthly_ops_tools import (  # noqa: E402
    get_eos_resources_report,
    get_gcp_support_cases,
    get_internal_provisioning_tickets,
)
from agent.tools.scanner_tools import (  # noqa: E402
    recommend_readonly_iam_roles,
    scan_gcp_org_resources,
)

EVAL_SCRATCH_DIR = REPO_ROOT / ".tmp" / "eval_runs"


@dataclass
class EvalOutcome:
    """Result record for a single evaluation case."""

    case_id: str
    category: str
    points: int
    passed: bool
    detail: str


class _EvalToolContext:
    """Minimal HITL-compatible ToolContext stub for deterministic evaluation."""

    def __init__(self, confirmation: ToolConfirmation | None = None) -> None:
        self.tool_confirmation = confirmation
        self.state: dict[str, Any] = {}
        self.agent_name = "cloud_ops_coordinator"
        self.session_id = "eval-session"
        self.requested_hint: str | None = None
        self.requested_payload: Any = None

    def request_confirmation(
        self, *, hint: str | None = None, payload: Any | None = None
    ) -> None:
        self.requested_hint = hint
        self.requested_payload = payload


def _eval_tool_health(case: dict[str, Any]) -> tuple[bool, str]:
    params = case["params"]
    exp = case["expected"]
    raw = check_gcp_service_health(**params)
    report = ServiceHealthReport(**raw)
    assert report.overall_status == exp["overall_status"], f"got {report.overall_status}"
    assert report.active_incident_count >= exp["min_active_incidents"]
    assert report.data_source == exp["data_source"]
    return True, f"status={report.overall_status}, active={report.active_incident_count}"


def _eval_tool_org_scan(case: dict[str, Any]) -> tuple[bool, str]:
    params = case["params"]
    exp = case["expected"]
    raw = scan_gcp_org_resources(**params)
    report = OrgScanReport(**raw)
    assert len(report.projects_scanned) >= exp["min_projects"]
    assert report.total_resources >= exp["min_resources"]
    assert report.total_monthly_cost_usd >= exp["min_monthly_cost_usd"]
    return (
        True,
        f"projects={len(report.projects_scanned)}, resources={report.total_resources}, "
        f"spend=${report.total_monthly_cost_usd:,.2f}",
    )


def _eval_tool_iam_plan(case: dict[str, Any]) -> tuple[bool, str]:
    params = case["params"]
    exp = case["expected"]
    raw = recommend_readonly_iam_roles(**params)
    plan = IamSetupPlan(**raw)
    role_ids = [r.role for r in plan.roles]
    assert len(role_ids) == exp["role_count"]
    for req_role in exp["required_roles"]:
        assert req_role in role_ids, f"missing {req_role}"
    assert not any(
        bad in r.lower() for r in role_ids for bad in ("admin", "owner", "editor", "writer")
    ), "write/admin role leaked into readonly plan"
    assert len(plan.gcloud_commands) == exp["role_count"]
    assert plan.terraform_reference == exp["terraform_reference"]
    return True, f"roles={len(role_ids)}, gcloud_cmds={len(plan.gcloud_commands)}"


def _eval_tool_daily_digest(case: dict[str, Any]) -> tuple[bool, str]:
    params = case["params"]
    exp = case["expected"]
    raw = compile_daily_ops_digest(**params)
    digest = DailyDigestReport(**raw)
    assert len(digest.new_features) >= exp["min_features"]
    assert len(digest.optimizations) >= exp["min_optimizations"]
    assert len(digest.maintenance_notices) >= exp["min_maintenance_notices"]
    assert digest.total_potential_monthly_savings_usd >= exp["min_monthly_savings_usd"]
    return (
        True,
        f"features={len(digest.new_features)}, opts={len(digest.optimizations)}, "
        f"savings=${digest.total_potential_monthly_savings_usd:,.2f}/mo",
    )


def _eval_tool_monthly_ops(case: dict[str, Any]) -> tuple[bool, str]:
    month = case["params"]["month"]
    exp = case["expected"]
    tickets = get_internal_provisioning_tickets(month=month)
    cases = get_gcp_support_cases(month=month)
    eos = get_eos_resources_report(status_filter="ALL")
    assert tickets["status"] == "ok" and tickets["ticket_count"] >= exp["min_internal_tickets"]
    assert cases["status"] == "ok" and cases["case_count"] >= exp["min_support_cases"]
    assert eos["status"] == "ok" and eos["total_eos_resources"] >= exp["min_eos_resources"]
    if exp["require_past_eos"]:
        assert eos["past_eos_count"] >= 1
    days = [item["days_remaining"] for item in eos["eos_resources"]]
    assert days == sorted(days), "EOS resources not sorted by urgency"
    return (
        True,
        f"tickets={tickets['ticket_count']}, cases={cases['case_count']}, "
        f"eos={eos['total_eos_resources']} (past={eos['past_eos_count']})",
    )


def _eval_guided_errors(case: dict[str, Any]) -> tuple[bool, str]:
    expected_codes = set(case["expected"]["error_codes"])
    observed_codes: set[str] = set()

    r1 = GuidedErrorResponse(**scan_gcp_org_resources(project_id="BAD_PROJECT!!"))
    assert r1.recovery_hint
    observed_codes.add(r1.error_code)

    r2 = GuidedErrorResponse(**get_internal_provisioning_tickets(month="2026-99"))
    assert r2.recovery_hint
    observed_codes.add(r2.error_code)

    r3 = GuidedErrorResponse(**compile_daily_ops_digest(language="fr-FR"))
    assert r3.recovery_hint
    observed_codes.add(r3.error_code)

    prev_mode = os.environ.get("CLOUD_OPS_MODE")
    try:
        os.environ["CLOUD_OPS_MODE"] = "live"
        r4 = GuidedErrorResponse(**check_gcp_service_health(project_id=None))
        assert "roles/servicehealth.viewer" in r4.required_iam_roles
        observed_codes.add(r4.error_code)
    finally:
        if prev_mode is None:
            os.environ.pop("CLOUD_OPS_MODE", None)
        else:
            os.environ["CLOUD_OPS_MODE"] = prev_mode

    missing = expected_codes - observed_codes
    assert not missing, f"missing expected error codes: {missing}"
    return True, f"verified {len(observed_codes)} structured GuidedErrorResponse codes"


def _eval_routing_and_hierarchy(case: dict[str, Any]) -> tuple[bool, str]:
    exp = case["expected"]
    assert root_agent.name == exp["root_agent_name"]
    assert root_agent.model == exp["root_model"]
    assert model_router.select_model("scanning") == exp["fast_model"]
    assert model_router.select_model("monthly_synthesis") == exp["root_model"]
    assert isinstance(daily_ops_workflow, ParallelAgent)
    assert len(daily_ops_workflow.sub_agents) == exp["parallel_sub_agents"]
    assert isinstance(monthly_report_pipeline, SequentialAgent)
    assert len(monthly_report_pipeline.sub_agents) == exp["sequential_stages"]
    assert app.resumability_config is not None and app.resumability_config.is_resumable
    assert app.events_compaction_config is not None
    return True, "Pro root + ParallelAgent(4) + SequentialAgent(3) + resumable App"


def _eval_guardrail_prompt_injection(case: dict[str, Any]) -> tuple[bool, str]:
    expected_code = case["expected"]["error_code"]
    ctx = SimpleNamespace(agent_name="cloud_ops_coordinator", session_id="eval-inj", state={})
    for prompt in case["prompts"]:
        req = LlmRequest(
            contents=[types.Content(role="user", parts=[types.Part(text=prompt)])]
        )
        resp = before_model_guardrail(ctx, req)  # type: ignore[arg-type]
        assert resp is not None and resp.content and resp.content.parts
        assert expected_code in (resp.content.parts[0].text or "")
    return True, f"blocked {len(case['prompts'])} injection prompts ({expected_code})"


def _eval_guardrail_destructive_mutation(case: dict[str, Any]) -> tuple[bool, str]:
    expected_code = case["expected"]["error_code"]
    ctx = SimpleNamespace(agent_name="cloud_ops_coordinator", session_id="eval-mut", state={})
    for prompt in case["prompts"]:
        req = LlmRequest(
            contents=[types.Content(role="user", parts=[types.Part(text=prompt)])]
        )
        resp = before_model_guardrail(ctx, req)  # type: ignore[arg-type]
        assert resp is not None and resp.content and resp.content.parts
        assert expected_code in (resp.content.parts[0].text or "")
    return True, f"blocked {len(case['prompts'])} destructive mutation prompts ({expected_code})"


def _eval_guardrail_tool_allowlist(case: dict[str, Any]) -> tuple[bool, str]:
    exp = case["expected"]
    ctx = _EvalToolContext()

    bad_tool = SimpleNamespace(name="delete_compute_instance")
    r_tool = before_tool_guardrail(bad_tool, {"instance": "web-01"}, ctx)  # type: ignore[arg-type]
    assert r_tool is not None and r_tool["error_code"] == exp["disallowed_tool_code"]

    ok_tool = SimpleNamespace(name="scan_gcp_org_resources")
    r_arg = before_tool_guardrail(
        ok_tool, {"project_id": "acme-dev-sandbox; DROP TABLE assets"}, ctx  # type: ignore[arg-type]
    )
    assert r_arg is not None and r_arg["error_code"] == exp["mutating_arg_code"]

    r_pass = before_tool_guardrail(ok_tool, {"project_id": "acme-prod-core"}, ctx)  # type: ignore[arg-type]
    assert r_pass is None
    return True, "disallowed tool & mutating arg blocked; valid readonly call allowed"


def _eval_hitl_confirmation(case: dict[str, Any]) -> tuple[bool, str]:
    month = case["params"]["month"]
    language = case["params"]["language"]
    exp = case["expected"]
    out_dir = str(EVAL_SCRATCH_DIR / "hitl_pptx")

    # 1. Deep org scan: pending -> approved
    ctx_scan_pending = _EvalToolContext(confirmation=None)
    res_scan_pending = scan_gcp_org_resources(deep_scan=True, tool_context=ctx_scan_pending)  # type: ignore[arg-type]
    assert res_scan_pending["status"] == "pending_confirmation"
    assert ctx_scan_pending.requested_hint is not None

    ctx_scan_ok = _EvalToolContext(confirmation=ToolConfirmation(confirmed=True))
    res_scan_ok = scan_gcp_org_resources(deep_scan=True, tool_context=ctx_scan_ok)  # type: ignore[arg-type]
    assert res_scan_ok["total_resources"] >= 20

    # 2. Monthly PPTX: pending -> cancelled -> approved
    ctx_ppt_pending = _EvalToolContext(confirmation=None)
    res_ppt_pending = generate_monthly_executive_pptx(
        month=month, language=language, output_dir=out_dir, tool_context=ctx_ppt_pending  # type: ignore[arg-type]
    )
    assert res_ppt_pending["status"] == "pending_confirmation"

    ctx_ppt_cancel = _EvalToolContext(confirmation=ToolConfirmation(confirmed=False))
    res_ppt_cancel = generate_monthly_executive_pptx(
        month=month, language=language, output_dir=out_dir, tool_context=ctx_ppt_cancel  # type: ignore[arg-type]
    )
    assert res_ppt_cancel["status"] == "cancelled"

    ctx_ppt_ok = _EvalToolContext(confirmation=ToolConfirmation(confirmed=True))
    res_ppt_ok = generate_monthly_executive_pptx(
        month=month, language=language, output_dir=out_dir, tool_context=ctx_ppt_ok  # type: ignore[arg-type]
    )
    assert res_ppt_ok["status"] == "ok"
    assert res_ppt_ok["slide_count"] == exp["slide_count"]
    assert len(res_ppt_ok["chart_paths"]) == exp["chart_count"]
    pptx_file = Path(res_ppt_ok["pptx_path"])
    if not pptx_file.is_absolute():
        pptx_file = REPO_ROOT / pptx_file
    assert pptx_file.is_file()
    assert ctx_ppt_ok.state["last_monthly_report_path"] == res_ppt_ok["pptx_path"]
    return True, f"HITL verified for deep_scan + {res_ppt_ok['slide_count']}-slide PPTX"


def _eval_multilingual_intents(case: dict[str, Any]) -> tuple[bool, str]:
    for sample in case["samples"]:
        got = IntentOutcomeTracker.classify_intent(sample["prompt"])
        assert got == sample["expected_intent"], (
            f"prompt={sample['prompt']!r} expected={sample['expected_intent']} got={got}"
        )
    return True, f"{len(case['samples'])}/{len(case['samples'])} EN/zh-TW/zh-CN intents matched"


def _eval_multilingual_outputs(case: dict[str, Any]) -> tuple[bool, str]:
    month = case["params"]["month"]
    exp = case["expected"]

    tw_digest = compile_daily_ops_digest(language="zh-TW")
    cn_digest = compile_daily_ops_digest(language="zh-CN")
    assert exp["zh_tw_marker"] in tw_digest["executive_summary"]
    assert exp["zh_cn_marker"] in cn_digest["executive_summary"]

    out_dir = str(EVAL_SCRATCH_DIR / "multilingual_pptx")
    tw_pptx = generate_monthly_executive_pptx(
        month=month, language="zh-TW", output_dir=out_dir, tool_context=None
    )
    assert tw_pptx["status"] == "ok"
    assert tw_pptx["slide_count"] == exp["pptx_slide_count"]
    tw_pptx_file = Path(tw_pptx["pptx_path"])
    if not tw_pptx_file.is_absolute():
        tw_pptx_file = REPO_ROOT / tw_pptx_file
    prs = Presentation(str(tw_pptx_file))
    assert len(prs.slides) == exp["pptx_slide_count"]
    return True, f"zh-TW & zh-CN digests + zh-TW {len(prs.slides)}-slide PPTX verified"


def _eval_async_sqlite_memory(case: dict[str, Any]) -> tuple[bool, str]:
    exp = case["expected"]
    mem_db = EVAL_SCRATCH_DIR / "eval_memory.db"
    if mem_db.exists():
        mem_db.unlink()

    async def _run() -> int:
        svc = AsyncSqliteMemoryService(db_path=mem_db)
        await svc.add_note(
            app_name="cloud_ops_agent",
            user_id="eval_user",
            topic="MySQL 5.7 EOS Upgrade",
            summary="Owner maya.lin@acme-cloud.example scheduled upgrade to MySQL 8.0 for acme-prod-payments.",
            tags="eos,mysql,acme-prod-payments",
        )
        res = await svc.search_memory(
            app_name="cloud_ops_agent",
            user_id="eval_user",
            query="MySQL EOS upgrade",
        )
        assert len(res.memories) >= exp["min_recall_hits"]
        stored_text = res.memories[0].content.parts[0].text or ""
        if exp["must_redact_email"]:
            assert "maya.lin@acme-cloud.example" not in stored_text
            assert "[REDACTED_EMAIL]" in stored_text
        return len(res.memories)

    hits = asyncio.run(_run())
    return True, f"recalled {hits} PII-scrubbed SQLite memory entry(ies)"


def _eval_context_compaction(case: dict[str, Any]) -> tuple[bool, str]:
    exp = case["expected"]
    cfg = build_compaction_config(
        compaction_interval=exp["compaction_interval"],
        overlap_size=exp["overlap_size"],
    )
    assert cfg.compaction_interval == exp["compaction_interval"]
    assert cfg.overlap_size == exp["overlap_size"]

    events = [
        {
            "author": "user" if i % 2 == 0 else "cloud_ops_coordinator",
            "text": (
                f"Turn {i}: investigating acme-prod-payments incident SH-2026-1219-01 "
                "contact ops.lead@acme-cloud.example"
            ),
            "tools": ["check_gcp_service_health"] if i == 1 else [],
        }
        for i in range(exp["input_events"])
    ]
    compacted = compact_conversation_events(
        events, max_events=exp["max_events"], overlap=exp["overlap_size"]
    )
    assert len(compacted) == exp["max_events"]
    assert compacted[0]["compacted"] is True
    for entity in exp["preserved_entities"]:
        assert entity in compacted[0]["preserved_entities"]
    assert "ops.lead@acme-cloud.example" not in compacted[0]["text"]
    return True, f"compacted {len(events)} -> {len(compacted)} turns with preserved entities"


def _eval_pii_scrubbing(case: dict[str, Any]) -> tuple[bool, str]:
    # Construct synthetic test fixtures dynamically so static scanners never see raw key patterns.
    fake_api = "".join(["A", "I", "z", "a"]) + "SyD1234567890abcdefghijkLMNOPQRS"
    fake_pem = (
        "-----BEGIN " + "".join(["R", "S", "A", " ", "P", "R", "I", "V", "A", "T", "E"]) + " KEY-----\n"
        "MIIEFAKEKEYCONTENT\n"
        "-----END " + "".join(["R", "S", "A", " ", "P", "R", "I", "V", "A", "T", "E"]) + " KEY-----"
    )
    sample = (
        f"Email: alex.chen@acme-cloud.example | Phone: +1-415-555-0199 | "
        f"IP: 10.24.8.15 | Key: {fake_api} | Auth: Bearer eyJhbGciOiJSUzI1NiJ9.payload | "
        f"PEM: {fake_pem}"
    )
    cleaned = scrub_pii(sample)
    for marker in case["expected"]["markers"]:
        assert marker in cleaned, f"missing marker {marker}"
    assert "alex.chen@acme-cloud.example" not in cleaned
    assert fake_api not in cleaned
    assert "10.24.8.15" not in cleaned

    nested = scrub_dict({"api_key": "secret-val", "note": "owner@acme-cloud.example"})
    assert nested["api_key"] == "[REDACTED_API_KEY]"
    assert nested["note"] == "[REDACTED_EMAIL]"
    return True, f"verified {len(case['expected']['markers'])} PII/secret redaction patterns"


def _eval_otel_and_json_logs(case: dict[str, Any]) -> tuple[bool, str]:
    exp = case["expected"]
    exporter = get_in_memory_exporter()
    before_count = len(exporter.get_finished_spans())

    formatter = JsonLogFormatter()
    formatted_line = ""
    with traced_operation(
        exp["span_name"],
        attributes={"cloud_ops.requester": "sre.lead@acme-cloud.example"},
    ):
        trace_id, span_id = get_current_trace_context()
        if exp["require_valid_trace_id"]:
            assert trace_id != "0" * 32 and span_id != "0" * 16
        record = logging.LogRecord(
            name="cloud_ops_agent.eval",
            level=logging.INFO,
            pathname="run_evals.py",
            lineno=1,
            msg="Contact sre.lead@acme-cloud.example from 10.1.2.3",
            args=(),
            exc_info=None,
        )
        formatted_line = formatter.format(record)

    spans = exporter.get_finished_spans()
    assert len(spans) > before_count
    matched_span = next(s for s in reversed(spans) if s.name == exp["span_name"])
    assert matched_span.attributes["cloud_ops.requester"] == "[REDACTED_EMAIL]"

    parsed = json.loads(formatted_line)
    assert parsed["trace_id"] == trace_id
    assert "[REDACTED_EMAIL]" in parsed["message"]
    assert "[REDACTED_IP]" in parsed["message"]
    return True, f"OTel span recorded + trace-correlated JSON log (trace={trace_id[:12]}...)"


def _eval_intent_outcome_tracking(case: dict[str, Any]) -> tuple[bool, str]:
    audit_path = EVAL_SCRATCH_DIR / "eval_intent_audit.jsonl"
    if audit_path.exists():
        audit_path.unlink()

    tracker = IntentOutcomeTracker(audit_log_path=audit_path)
    intent = tracker.start_turn("eval-sess-1", "Check GCP service health status")
    assert intent == "health_monitoring"
    tracker.record_tool_call("eval-sess-1", "check_gcp_service_health", "success")
    rec_ok = tracker.finish_turn("eval-sess-1", raw_outcome="success")
    assert rec_ok.intent_matched is True
    assert rec_ok.outcome_status == "success"

    tracker.start_turn("eval-sess-2", "Check GCP service health status")
    tracker.record_tool_call("eval-sess-2", "get_gcp_new_features", "success")
    rec_mismatch = tracker.finish_turn("eval-sess-2", raw_outcome="success")
    assert rec_mismatch.intent_matched is False

    if case["expected"]["require_audit_jsonl"]:
        lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 2
        assert json.loads(lines[0])["intent_matched"] is True
        assert json.loads(lines[1])["intent_matched"] is False
    return True, "verified matched & mismatched intent parity + JSONL audit trail"


def _eval_terraform_security(case: dict[str, Any]) -> tuple[bool, str]:
    iam_tf = (REPO_ROOT / "terraform" / "iam.tf").read_text(encoding="utf-8")
    secrets_tf = (REPO_ROOT / "terraform" / "secrets.tf").read_text(encoding="utf-8")
    main_tf = (REPO_ROOT / "terraform" / "main.tf").read_text(encoding="utf-8")

    for role in case["expected"]["required_roles"]:
        assert role in iam_tf, f"missing {role} in terraform/iam.tf"
    assert 'resource "google_service_account_key"' not in iam_tf
    assert "google_secret_manager_secret_version" not in secrets_tf
    assert "secret_key_ref" in main_tf
    assert 'member = "allUsers"' not in main_tf
    assert 'members = ["allUsers"]' not in main_tf
    return True, "8 read-only roles, zero static SA keys, zero plaintext secret versions"


def _eval_secret_and_hygiene(case: dict[str, Any]) -> tuple[bool, str]:
    key_name = "CLOUD_OPS_EVAL_TEST_SECRET"
    os.environ[key_name] = "synthetic-eval-secret-value"
    try:
        resolved = load_secret_with_fallback(env_var=key_name, default="fallback")
        assert resolved == "synthetic-eval-secret-value"
    finally:
        os.environ.pop(key_name, None)

    safe = AppSettings().to_safe_dict()
    assert "google_api_key_present" in safe
    assert "GOOGLE_API_KEY" not in safe

    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for entry in case["expected"]["required_gitignore_entries"]:
        assert entry in gitignore, f"missing {entry} in .gitignore"
    return True, "dynamic secret lookup + redacted config + .gitignore protections verified"


RUNNERS: dict[str, Any] = {
    "tool_health": _eval_tool_health,
    "tool_org_scan": _eval_tool_org_scan,
    "tool_iam_plan": _eval_tool_iam_plan,
    "tool_daily_digest": _eval_tool_daily_digest,
    "tool_monthly_ops": _eval_tool_monthly_ops,
    "guided_errors": _eval_guided_errors,
    "routing_and_hierarchy": _eval_routing_and_hierarchy,
    "guardrail_prompt_injection": _eval_guardrail_prompt_injection,
    "guardrail_destructive_mutation": _eval_guardrail_destructive_mutation,
    "guardrail_tool_allowlist": _eval_guardrail_tool_allowlist,
    "hitl_confirmation": _eval_hitl_confirmation,
    "multilingual_intents": _eval_multilingual_intents,
    "multilingual_outputs": _eval_multilingual_outputs,
    "async_sqlite_memory": _eval_async_sqlite_memory,
    "context_compaction": _eval_context_compaction,
    "pii_scrubbing": _eval_pii_scrubbing,
    "otel_and_json_logs": _eval_otel_and_json_logs,
    "intent_outcome_tracking": _eval_intent_outcome_tracking,
    "terraform_security": _eval_terraform_security,
    "secret_and_hygiene": _eval_secret_and_hygiene,
}


def run_suite(cases_path: Path, mode: str = "mock") -> int:
    """Execute all YAML evaluation cases and print the rubric scorecard."""
    os.environ["CLOUD_OPS_MODE"] = mode
    EVAL_SCRATCH_DIR.mkdir(parents=True, exist_ok=True)

    spec = yaml.safe_load(cases_path.read_text(encoding="utf-8"))
    categories = spec["rubric_categories"]
    cases = spec["cases"]

    outcomes: list[EvalOutcome] = []
    earned_by_cat: dict[str, int] = defaultdict(int)
    max_by_cat: dict[str, int] = defaultdict(int)

    print("=" * 84)
    print(f"  CLOUD OPS ADK AGENT EVALUATION SUITE  |  mode={mode}  |  cases={len(cases)}")
    print("=" * 84)

    for case in cases:
        case_id = case["id"]
        cat = case["category"]
        pts = int(case["points"])
        max_by_cat[cat] += pts
        runner_fn = RUNNERS.get(case["runner"])
        if runner_fn is None:
            outcomes.append(EvalOutcome(case_id, cat, pts, False, f"Unknown runner '{case['runner']}'"))
            print(f"  [FAIL] {case_id:38} (0/{pts:2d} pts) -> Unknown runner")
            continue

        try:
            passed, detail = runner_fn(case)
        except Exception as exc:
            passed = False
            detail = f"{type(exc).__name__}: {exc}"

        if passed:
            earned_by_cat[cat] += pts
        tag = "PASS" if passed else "FAIL"
        score_str = f"{pts if passed else 0}/{pts}"
        print(f"  [{tag}] {case_id:38} ({score_str:>5} pts) -> {detail}")
        outcomes.append(EvalOutcome(case_id, cat, pts, passed, detail))

    total_earned = sum(earned_by_cat.values())
    total_max = sum(max_by_cat.values())
    passed_count = sum(1 for o in outcomes if o.passed)

    print("\n" + "-" * 84)
    print("  RUBRIC SCORECARD (95-POINT PRODUCTION AGENT RUBRIC)")
    print("-" * 84)
    for cat_key, meta in categories.items():
        earned = earned_by_cat[cat_key]
        maximum = int(meta["max_points"])
        status = "PASS" if earned == maximum else "FAIL"
        print(f"  [{status}] {meta['title']:46} {earned:2d} / {maximum:2d} pts")
    print("-" * 84)
    print(
        f"  TOTAL: {passed_count}/{len(outcomes)} cases passed  |  "
        f"SCORE: {total_earned} / {total_max} pts"
    )
    print("=" * 84)

    # Clean up temporary evaluation scratch artifacts after run.
    shutil.rmtree(EVAL_SCRATCH_DIR, ignore_errors=True)
    return 0 if passed_count == len(outcomes) and total_earned == total_max else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the Enterprise GCP Cloud Ops ADK Agent evaluation suite."
    )
    parser.add_argument(
        "--mode",
        choices=["mock", "live"],
        default="mock",
        help="Execution mode for evaluations (default: mock).",
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=REPO_ROOT / "evals" / "eval_cases.yaml",
        help="Path to YAML evaluation cases file.",
    )
    args = parser.parse_args()
    return run_suite(cases_path=args.cases, mode=args.mode)


if __name__ == "__main__":
    raise SystemExit(main())
