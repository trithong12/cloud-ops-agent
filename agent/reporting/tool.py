"""ADK tool wrapper for generating the Monthly GCP Executive PPTX Report.

Provides input validation with structured :class:`GuidedErrorResponse` payloads,
Human-in-the-Loop (HITL) approval via ``ToolContext.request_confirmation``,
session state tracking, and end-to-end compilation from synthetic Acme Cloud
Corp operational datasets.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.adk.tools import ToolContext

from agent.config import SUPPORTED_LANGUAGES, SupportedLanguage, settings
from agent.data.synthetic_org import (
    ORG_METADATA,
    get_daily_digest_data,
    get_eos_resources,
    get_gcp_support_tickets,
    get_internal_tickets,
    get_org_resources,
    get_service_health_incidents,
)
from agent.reporting.ppt_generator import build_monthly_report_pptx
from agent.schemas import (
    EosResourceItem,
    GcpResourceItem,
    GcpSupportTicketItem,
    GuidedErrorResponse,
    InternalTicketItem,
    MonthlyReportPayload,
    OptimizationRecommendation,
    OrgScanReport,
    ServiceHealthIncident,
    ServiceHealthReport,
)

_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def compile_monthly_report_payload(
    month: str = "2026-12",
    language: SupportedLanguage = "en",
    org_id: str | None = None,
) -> MonthlyReportPayload:
    """Compile a validated ``MonthlyReportPayload`` from Acme Cloud Corp datasets.

    Args:
        month: Reporting month in ``YYYY-MM`` format (e.g., ``"2026-12"``).
        language: Target report language (``"en"``, ``"zh-TW"``, or ``"zh-CN"``).
        org_id: Optional GCP organization ID override. Defaults to the configured
            synthetic organization ID (``123456789012``).

    Returns:
        A fully populated and Pydantic-validated :class:`MonthlyReportPayload`.
    """
    resolved_org_id = (org_id or settings.gcp_org_id or ORG_METADATA["org_id"]).strip()
    org_name = settings.org_display_name or ORG_METADATA["org_name"]
    now_iso = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    # 1. Service Health
    raw_incidents = get_service_health_incidents(include_resolved=True)
    incidents = [ServiceHealthIncident(**item) for item in raw_incidents]
    active_count = sum(1 for inc in incidents if inc.status in ("active", "investigating"))
    has_critical_active = any(
        inc.severity == "critical" and inc.status in ("active", "investigating")
        for inc in incidents
    )
    overall_status = (
        "outage"
        if has_critical_active
        else ("degraded" if active_count > 0 else "healthy")
    )
    service_health = ServiceHealthReport(
        org_id=resolved_org_id,
        checked_at=now_iso,
        overall_status=overall_status,  # type: ignore[arg-type]
        active_incident_count=active_count,
        incidents=incidents,
        data_source="mock",
    )

    # 2. Organization Inventory
    raw_resources = get_org_resources()
    resources = [GcpResourceItem(**item) for item in raw_resources]
    projects_scanned = sorted({r.project_id for r in resources})
    counts_by_service = dict(Counter(r.service for r in resources))
    counts_by_project = dict(Counter(r.project_id for r in resources))
    total_spend = round(sum(r.monthly_cost_usd for r in resources), 2)

    org_scan = OrgScanReport(
        org_id=resolved_org_id,
        org_name=org_name,
        scanned_at=now_iso,
        projects_scanned=projects_scanned,
        total_resources=len(resources),
        total_monthly_cost_usd=total_spend,
        counts_by_service=counts_by_service,
        counts_by_project=counts_by_project,
        resources=resources,
        data_source="mock",
    )

    # 3. FinOps Optimizations, Internal Tickets, GCP Support Cases, EOS Tracker
    digest_data = get_daily_digest_data()
    optimizations = [OptimizationRecommendation(**o) for o in digest_data["optimizations"]]
    internal_tickets = [InternalTicketItem(**t) for t in get_internal_tickets()]
    gcp_support_tickets = [GcpSupportTicketItem(**c) for c in get_gcp_support_tickets()]
    eos_resources = [EosResourceItem(**e) for e in get_eos_resources()]

    monthly_savings = round(
        sum(o.estimated_monthly_savings_usd for o in optimizations), 2
    )
    past_eos_count = sum(1 for e in eos_resources if e.days_remaining < 0)

    kpi_summary = {
        "total_resources": len(resources),
        "projects_count": len(projects_scanned),
        "total_monthly_spend_usd": total_spend,
        "internal_tickets_count": len(internal_tickets),
        "gcp_support_cases_count": len(gcp_support_tickets),
        "total_tickets_handled": len(internal_tickets) + len(gcp_support_tickets),
        "eos_action_items_count": len(eos_resources),
        "past_eos_count": past_eos_count,
        "approaching_eos_count": len(eos_resources) - past_eos_count,
        "projected_monthly_savings_usd": monthly_savings,
        "projected_annual_savings_usd": round(monthly_savings * 12.0, 2),
        "active_service_health_incidents": active_count,
    }

    return MonthlyReportPayload(
        org_id=resolved_org_id,
        org_name=org_name,
        report_month=month,
        generated_at=now_iso,
        language=language,
        service_health=service_health,
        org_scan=org_scan,
        optimizations=optimizations,
        internal_tickets=internal_tickets,
        gcp_support_tickets=gcp_support_tickets,
        eos_resources=eos_resources,
        kpi_summary=kpi_summary,
    )


def generate_monthly_executive_pptx(
    month: str = "2026-12",
    language: str = "en",
    output_dir: str = "output",
    org_id: str | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Generate the 7-slide Monthly GCP Executive Achievement Report PowerPoint (.pptx).

    Compiles multi-project resource inventory, internal cloud provisioning tickets,
    GCP Customer Care support cases, End-of-Support (EOS) risk items, and FinOps
    savings recommendations into high-DPI Matplotlib charts and an executive 16:9
    PowerPoint deck. Enforces Human-in-the-Loop (HITL) reviewer approval whenever
    invoked inside an ADK session with ``tool_context``.

    Args:
        month: Target reporting month in strict ``YYYY-MM`` format (e.g., ``"2026-12"``).
        language: Slide narrative and chart localization language. Supported values:
            ``"en"`` (English), ``"zh-TW"`` (Traditional Chinese), or ``"zh-CN"``
            (Simplified Chinese).
        output_dir: Workspace-relative destination directory for the exported ``.pptx``
            deck (defaults to ``"output"``). Must not contain parent-directory
            traversal (``..``).
        org_id: Optional GCP organization ID override. Defaults to the configured
            organization ID (``123456789012`` for Acme Cloud Corp).
        tool_context: Optional Google ADK ``ToolContext`` injected automatically by
            the runner. Used for HITL confirmation (``request_confirmation``) and
            persisting ``last_monthly_report_path`` in session state.

    Returns:
        Dictionary payload with one of four outcomes:
        - ``{"status": "ok", "pptx_path": ..., "slide_count": 7, "chart_paths": [...], "kpi_summary": {...}, ...}``
          on successful generation.
        - ``{"status": "pending_confirmation", ...}`` when awaiting HITL approval.
        - ``{"status": "cancelled", ...}`` when the reviewer declines generation.
        - ``GuidedErrorResponse`` dict (``{"status": "error", "error_code": ..., "recovery_hint": ...}``)
          when parameters are invalid or rendering fails.

    Raises:
        Never raises uncaught validation or I/O exceptions directly to the LLM;
        all recoverable failures are returned as structured ``GuidedErrorResponse`` dicts.
    """
    # 1. Validate month format (YYYY-MM)
    clean_month = (month or "").strip()
    if not _MONTH_PATTERN.match(clean_month):
        return GuidedErrorResponse(
            error_code="INVALID_MONTH_FORMAT",
            message=f"Invalid reporting month '{month}'. Expected strict YYYY-MM format (e.g., '2026-12').",
            recovery_hint=(
                "Provide a valid four-digit year and two-digit month between 01 and 12, "
                "such as month='2026-12' or month='2026-11', and retry."
            ),
            docs_reference="https://en.wikipedia.org/wiki/ISO_8601#Calendar_dates",
        ).model_dump()

    # 2. Validate language
    clean_lang = (language or "").strip()
    if clean_lang not in SUPPORTED_LANGUAGES:
        allowed = ", ".join(SUPPORTED_LANGUAGES)
        return GuidedErrorResponse(
            error_code="UNSUPPORTED_LANGUAGE",
            message=f"Unsupported language '{language}'. Supported languages are: {allowed}.",
            recovery_hint=(
                f"Re-invoke generate_monthly_executive_pptx with language set to one of: "
                f"{allowed} (e.g., language='en' or language='zh-TW')."
            ),
            docs_reference="https://cloud.google.com/docs",
        ).model_dump()

    # 3. Validate output_dir safety
    clean_out_dir = (output_dir or "").strip()
    if not clean_out_dir or ".." in Path(clean_out_dir).parts:
        return GuidedErrorResponse(
            error_code="INVALID_OUTPUT_DIR",
            message=f"Invalid output directory '{output_dir}'. Directory must be non-empty and free of '..' path traversal.",
            recovery_hint="Use a clean workspace-relative output folder such as output_dir='output'.",
            docs_reference="https://cloud.google.com/docs",
        ).model_dump()

    # 4. Human-in-the-Loop (HITL) confirmation gate
    if tool_context is not None:
        confirmation = tool_context.tool_confirmation
        if confirmation is None:
            tool_context.request_confirmation(
                hint=(
                    f"Approve generating the {clean_month} Monthly GCP Executive PPTX report "
                    f"({clean_lang}) into '{clean_out_dir}'?"
                ),
                payload={
                    "action": "generate_monthly_executive_pptx",
                    "month": clean_month,
                    "language": clean_lang,
                    "output_dir": clean_out_dir,
                },
            )
            return {
                "status": "pending_confirmation",
                "action": "generate_monthly_executive_pptx",
                "month": clean_month,
                "language": clean_lang,
                "message": "Human-in-the-loop approval requested before exporting the executive PPTX deck.",
            }
        if not confirmation.confirmed:
            return {
                "status": "cancelled",
                "message": "Executive PPTX export was declined by the reviewer.",
                "recovery_hint": "Adjust parameters or re-run when ready for approval.",
            }

    # 5. Compile payload, generate high-DPI charts, and build executive .pptx
    try:
        payload = compile_monthly_report_payload(
            month=clean_month,
            language=clean_lang,  # type: ignore[arg-type]
            org_id=org_id,
        )
        filename = (
            f"acme_gcp_monthly_report_{clean_month}.pptx"
            if clean_lang == "en"
            else f"acme_gcp_monthly_report_{clean_month}_{clean_lang}.pptx"
        )
        output_path = Path(clean_out_dir) / filename
        charts_dir = settings.tmp_dir / "charts" / f"{clean_month}_{clean_lang}"

        artifact = build_monthly_report_pptx(
            payload=payload,
            output_path=output_path,
            charts_dir=charts_dir,
            language=clean_lang,
        )
    except Exception as exc:
        return GuidedErrorResponse(
            error_code="PPTX_GENERATION_FAILED",
            message=f"Failed to generate monthly executive PPTX report: {exc}",
            recovery_hint=(
                "Verify that python-pptx, matplotlib, and Pillow are installed in the active "
                "virtual environment and that the output and .tmp directories are writable."
            ),
            docs_reference="https://python-pptx.readthedocs.io/",
        ).model_dump()

    if tool_context is not None:
        tool_context.state["last_monthly_report_path"] = artifact.pptx_path
        tool_context.state["last_monthly_report_month"] = clean_month
        tool_context.state["last_monthly_report_language"] = clean_lang

    result = artifact.model_dump()
    result["status"] = "ok"
    return result
