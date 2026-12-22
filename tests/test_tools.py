"""Unit tests for all Cloud Ops ADK tools, Pydantic validation, and GuidedErrorResponse."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from agent.memory.async_memory import AsyncSqliteMemoryService
from agent.reporting.tool import generate_monthly_executive_pptx
from agent.schemas import (
    DailyDigestReport,
    GuidedErrorResponse,
    IamSetupPlan,
    OrgScanReport,
    ServiceHealthReport,
)
from agent.tools.daily_digest_tools import (
    compile_daily_ops_digest,
    get_gcp_new_features,
    get_maintenance_notices,
    get_resource_optimizations,
)
from agent.tools.health_tools import check_gcp_service_health
from agent.tools.memory_tools import save_ops_decision_to_memory
from agent.tools.monthly_ops_tools import (
    get_eos_resources_report,
    get_gcp_support_cases,
    get_internal_provisioning_tickets,
)
from agent.tools.scanner_tools import (
    recommend_readonly_iam_roles,
    scan_gcp_org_resources,
)
from tests.conftest import StubToolContext


def test_all_tools_have_google_style_docstrings() -> None:
    """Every exposed ADK tool must document Args and Returns clearly."""
    tools = [
        check_gcp_service_health,
        scan_gcp_org_resources,
        recommend_readonly_iam_roles,
        get_gcp_new_features,
        get_resource_optimizations,
        get_maintenance_notices,
        compile_daily_ops_digest,
        get_internal_provisioning_tickets,
        get_gcp_support_cases,
        get_eos_resources_report,
        save_ops_decision_to_memory,
        generate_monthly_executive_pptx,
    ]
    for fn in tools:
        doc = inspect.getdoc(fn) or ""
        assert "Args:" in doc, f"{fn.__name__} missing Args: docstring section"
        assert "Returns:" in doc, f"{fn.__name__} missing Returns: docstring section"


def test_check_gcp_service_health_mock_and_filters() -> None:
    full = ServiceHealthReport(**check_gcp_service_health(region="global", severity="ALL"))
    assert full.org_id == "123456789012"
    assert full.overall_status == "degraded"
    assert full.active_incident_count >= 1
    assert full.data_source == "mock"

    scoped = ServiceHealthReport(
        **check_gcp_service_health(
            region="us-central1",
            severity="high",
            project_id="acme-prod-payments",
            language="zh-TW",
        )
    )
    assert all(inc.severity == "high" for inc in scoped.incidents)
    assert all("acme-prod-payments" in inc.impacted_projects for inc in scoped.incidents)


@pytest.mark.parametrize(
    ("kwargs", "expected_code"),
    [
        ({"region": "INVALID REGION!"}, "INVALID_REGION"),
        ({"severity": "EXTREME"}, "INVALID_SEVERITY"),
        ({"language": "ja-JP"}, "UNSUPPORTED_LANGUAGE"),
        ({"project_id": "BAD_PROJ!"}, "INVALID_PROJECT_ID"),
        ({"project_id": "acme-nonexistent-99"}, "PROJECT_NOT_FOUND"),
    ],
)
def test_check_gcp_service_health_guided_errors(
    kwargs: dict[str, str], expected_code: str
) -> None:
    err = GuidedErrorResponse(**check_gcp_service_health(**kwargs))
    assert err.status == "error"
    assert err.error_code == expected_code
    assert err.recovery_hint


def test_check_gcp_service_health_live_mode_missing_project(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLOUD_OPS_MODE", "live")
    err = GuidedErrorResponse(**check_gcp_service_health(project_id=None))
    assert err.error_code == "MISSING_PROJECT_ID_FOR_LIVE_HEALTH"
    assert "roles/servicehealth.viewer" in err.required_iam_roles


def test_scan_gcp_org_resources_and_filters() -> None:
    full = OrgScanReport(**scan_gcp_org_resources(org_id="123456789012"))
    assert len(full.projects_scanned) == 5
    assert full.total_resources >= 20
    assert full.total_monthly_cost_usd > 0

    gke_only = OrgScanReport(
        **scan_gcp_org_resources(project_id="acme-prod-core", resource_type="GKE")
    )
    assert gke_only.projects_scanned == ["acme-prod-core"]
    assert all(r.service == "GKE" for r in gke_only.resources)


@pytest.mark.parametrize(
    ("kwargs", "expected_code"),
    [
        ({"org_id": "not-numeric"}, "INVALID_ORG_ID"),
        ({"project_id": "UPPER_BAD"}, "INVALID_PROJECT_ID"),
        ({"project_id": "acme-unknown-proj"}, "PROJECT_NOT_FOUND"),
    ],
)
def test_scan_gcp_org_resources_guided_errors(
    kwargs: dict[str, str], expected_code: str
) -> None:
    err = GuidedErrorResponse(**scan_gcp_org_resources(**kwargs))
    assert err.error_code == expected_code


def test_recommend_readonly_iam_roles_all_scopes() -> None:
    for scope in ("organization", "folder", "project"):
        plan = IamSetupPlan(**recommend_readonly_iam_roles(scope=scope))
        assert len(plan.roles) == 8
        assert len(plan.gcloud_commands) == 8
        assert plan.terraform_reference == "terraform/iam.tf"
        assert "NEVER export" in plan.authentication_best_practice
        for rec in plan.roles:
            assert not any(
                w in rec.role.lower() for w in ("admin", "owner", "editor", "writer")
            )

    assert GuidedErrorResponse(**recommend_readonly_iam_roles(scope="tenant")).error_code == "INVALID_IAM_SCOPE"
    assert GuidedErrorResponse(**recommend_readonly_iam_roles(org_id="abc")).error_code == "INVALID_ORG_ID"
    assert (
        GuidedErrorResponse(**recommend_readonly_iam_roles(service_account_email="bad")).error_code
        == "INVALID_SERVICE_ACCOUNT_EMAIL"
    )


def test_daily_digest_tools_and_localization() -> None:
    feats = get_gcp_new_features(category="GKE", days_back=30, language="en")
    assert feats["status"] == "ok" and feats["feature_count"] >= 1
    assert GuidedErrorResponse(**get_gcp_new_features(days_back=999)).error_code == "INVALID_DAYS_BACK"

    opts = get_resource_optimizations(category="cost", min_monthly_savings_usd=100.0)
    assert opts["status"] == "ok" and opts["recommendation_count"] >= 1
    savings = [o["estimated_monthly_savings_usd"] for o in opts["optimizations"]]
    assert savings == sorted(savings, reverse=True)
    assert (
        GuidedErrorResponse(**get_resource_optimizations(min_monthly_savings_usd=-5.0)).error_code
        == "INVALID_SAVINGS_THRESHOLD"
    )
    assert (
        GuidedErrorResponse(**get_resource_optimizations(category="unknown")).error_code
        == "INVALID_OPTIMIZATION_CATEGORY"
    )

    mnt = get_maintenance_notices(days_ahead=60)
    assert mnt["status"] == "ok" and mnt["notice_count"] >= 1
    assert GuidedErrorResponse(**get_maintenance_notices(days_ahead=0)).error_code == "INVALID_DAYS_AHEAD"

    ctx = StubToolContext()
    en_digest = DailyDigestReport(**compile_daily_ops_digest(language="en", tool_context=ctx))  # type: ignore[arg-type]
    assert en_digest.total_potential_monthly_savings_usd > 0
    assert "daily_digest_cache" in ctx.state
    assert ctx.state["user:language"] == "en"

    tw_digest = DailyDigestReport(**compile_daily_ops_digest(language="zh-TW"))
    assert "每日 GCP 維運摘要" in tw_digest.executive_summary

    cn_digest = DailyDigestReport(**compile_daily_ops_digest(language="zh-CN"))
    assert "每日 GCP 运维摘要" in cn_digest.executive_summary


def test_monthly_ops_tools_and_guided_errors() -> None:
    tickets = get_internal_provisioning_tickets(month="2026-12")
    assert tickets["status"] == "ok" and tickets["ticket_count"] >= 1
    assert (
        GuidedErrorResponse(**get_internal_provisioning_tickets(month="2026-13")).error_code
        == "INVALID_MONTH_FORMAT"
    )

    cases = get_gcp_support_cases(month="2026-12", severity="P2", status="ALL")
    assert cases["status"] == "ok"
    assert all(c["severity"] == "P2" for c in cases["support_cases"])
    assert GuidedErrorResponse(**get_gcp_support_cases(severity="P9")).error_code == "INVALID_SEVERITY"
    assert GuidedErrorResponse(**get_gcp_support_cases(status="archived")).error_code == "INVALID_CASE_STATUS"

    eos = get_eos_resources_report(status_filter="ALL")
    assert eos["status"] == "ok" and eos["past_eos_count"] >= 1
    days = [item["days_remaining"] for item in eos["eos_resources"]]
    assert days == sorted(days)
    assert (
        GuidedErrorResponse(**get_eos_resources_report(status_filter="unknown")).error_code
        == "INVALID_EOS_STATUS_FILTER"
    )


def test_save_ops_decision_to_memory_scrubs_pii(workspace_tmp_dir: Path) -> None:
    mem_db = workspace_tmp_dir / "tool_mem.db"
    mem_svc = AsyncSqliteMemoryService(db_path=mem_db)
    ctx = StubToolContext(memory_service=mem_svc)

    res = save_ops_decision_to_memory(
        topic="GKE 1.27 EOS Remediation",
        summary="Assigned to alice.wu@acme-cloud.example (phone +1-415-555-0142) for acme-prod-core.",
        tags="eos,gke",
        tool_context=ctx,  # type: ignore[arg-type]
    )
    assert res["status"] == "ok"
    assert res["pii_scrubbed"] is True
    assert "alice.wu@acme-cloud.example" not in res["summary"]
    assert "[REDACTED_EMAIL]" in res["summary"]
    assert "[REDACTED_PHONE]" in res["summary"]
    assert mem_db.is_file()
    assert len(ctx.state["ops_decisions"]) == 1

    err = GuidedErrorResponse(**save_ops_decision_to_memory(topic="", summary="   "))
    assert err.error_code == "INVALID_MEMORY_ENTRY"
