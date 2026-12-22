"""Monthly GCP Operations tools: internal tickets, GCP support cases, and EOS resource audit."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from agent.config import load_settings
from agent.data.synthetic_org import (
    PROJECT_CATALOG,
    get_eos_resources,
    get_gcp_support_tickets,
    get_internal_tickets,
)
from agent.observability.tracing import traced_operation
from agent.schemas import (
    EosResourceItem,
    GcpSupportTicketItem,
    GuidedErrorResponse,
    InternalTicketItem,
)

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
_KNOWN_PROJECTS: tuple[str, ...] = tuple(p["project_id"] for p in PROJECT_CATALOG)
_VALID_CASE_SEVERITIES: frozenset[str] = frozenset({"ALL", "P1", "P2", "P3", "P4"})
_VALID_CASE_STATUSES: frozenset[str] = frozenset(
    {"ALL", "open", "in_progress", "waiting_on_customer", "resolved"}
)
_VALID_EOS_STATUSES: frozenset[str] = frozenset(
    {"ALL", "past_eos", "approaching_eos", "deprecated"}
)


def _error_response(
    *,
    error_code: str,
    message: str,
    recovery_hint: str,
    required_iam_roles: list[str] | None = None,
    docs_reference: str = "https://cloud.google.com/support/docs",
) -> dict[str, Any]:
    return GuidedErrorResponse(
        error_code=error_code,
        message=message,
        recovery_hint=recovery_hint,
        required_iam_roles=required_iam_roles or [],
        docs_reference=docs_reference,
    ).model_dump()


def _validate_month(month: str) -> dict[str, Any] | None:
    if not isinstance(month, str) or not _MONTH_RE.match(month.strip()):
        return _error_response(
            error_code="INVALID_MONTH_FORMAT",
            message=f"Invalid reporting month '{month}'. Expected YYYY-MM format.",
            recovery_hint="Provide a month formatted as YYYY-MM (for example, '2026-11' or '2026-12').",
        )
    return None


def _validate_project(project_id: str | None) -> tuple[str | None, dict[str, Any] | None]:
    if project_id is None:
        return None, None
    clean = project_id.strip()
    if not _PROJECT_ID_RE.match(clean):
        return None, _error_response(
            error_code="INVALID_PROJECT_ID",
            message=f"Invalid GCP project_id format: '{project_id}'.",
            recovery_hint=f"Use a valid lowercase GCP project ID (known mock projects: {', '.join(_KNOWN_PROJECTS)}).",
        )
    if load_settings().mode == "mock" and clean not in _KNOWN_PROJECTS:
        return None, _error_response(
            error_code="PROJECT_NOT_FOUND",
            message=f"Project '{clean}' not found in Acme Cloud Corp inventory.",
            recovery_hint=f"Valid mock projects: {', '.join(_KNOWN_PROJECTS)}.",
        )
    return clean, None


def get_internal_provisioning_tickets(
    month: str = "2026-12",
    team: str | None = None,
    project_id: str | None = None,
) -> dict[str, Any]:
    """Retrieve monthly internal cloud provisioning, access, firewall, and change tickets.

    Args:
        month: Reporting month in ``YYYY-MM`` format (default ``"2026-12"``).
        team: Optional internal engineering team filter (case-insensitive substring).
        project_id: Optional GCP project ID filter.

    Returns:
        Dictionary containing validated :class:`InternalTicketItem` records and roll-up
        counts by team, action type, and status, or a :class:`GuidedErrorResponse`.

    Raises:
        Does not raise on validation errors; returns ``GuidedErrorResponse``.
    """
    with traced_operation(
        "tool.get_internal_provisioning_tickets",
        attributes={
            "cloud_ops.month": month,
            "cloud_ops.team": team or "all",
            "gcp.project_id": project_id or "all",
        },
    ):
        err = _validate_month(month)
        if err:
            return err

        clean_project, proj_err = _validate_project(project_id)
        if proj_err:
            return proj_err

        raw_tickets = get_internal_tickets(project_id=clean_project)
        if team:
            team_lower = team.strip().lower()
            raw_tickets = [t for t in raw_tickets if team_lower in t["team"].lower()]

        exact_month = [t for t in raw_tickets if t["requested_date"].startswith(month.strip())]
        selected = exact_month if exact_month else raw_tickets

        validated = [InternalTicketItem(**t) for t in selected]
        return {
            "status": "ok",
            "org_id": load_settings().gcp_org_id,
            "report_month": month.strip(),
            "ticket_count": len(validated),
            "counts_by_team": dict(Counter(t.team for t in validated)),
            "counts_by_action": dict(Counter(t.action_type for t in validated)),
            "counts_by_status": dict(Counter(t.status for t in validated)),
            "tickets": [t.model_dump() for t in validated],
        }


def get_gcp_support_cases(
    month: str = "2026-12",
    severity: str = "ALL",
    status: str = "ALL",
) -> dict[str, Any]:
    """Retrieve Google Cloud Customer Care support cases for the reporting month.

    Args:
        month: Reporting month in ``YYYY-MM`` format (default ``"2026-12"``).
        severity: Severity filter: ``"ALL"``, ``"P1"``, ``"P2"``, ``"P3"``, or ``"P4"``.
        status: Case lifecycle status filter: ``"ALL"``, ``"open"``, ``"in_progress"``,
            ``"waiting_on_customer"``, or ``"resolved"``.

    Returns:
        Dictionary containing validated :class:`GcpSupportTicketItem` entries and
        severity/status breakdowns, or a :class:`GuidedErrorResponse`.

    Raises:
        Does not raise on validation errors; returns ``GuidedErrorResponse``.
    """
    with traced_operation(
        "tool.get_gcp_support_cases",
        attributes={
            "cloud_ops.month": month,
            "cloud_ops.severity": severity,
            "cloud_ops.status": status,
        },
    ):
        err = _validate_month(month)
        if err:
            return err

        clean_sev = (severity or "ALL").strip().upper()
        if clean_sev not in _VALID_CASE_SEVERITIES:
            return _error_response(
                error_code="INVALID_SEVERITY",
                message=f"Invalid GCP support case severity '{severity}'.",
                recovery_hint="Use one of: ALL, P1, P2, P3, P4.",
                required_iam_roles=["roles/support.techSupportViewer"],
            )

        clean_status = (status or "ALL").strip()
        if clean_status.upper() == "ALL":
            clean_status = "ALL"
        elif clean_status.lower() in _VALID_CASE_STATUSES:
            clean_status = clean_status.lower()
        else:
            return _error_response(
                error_code="INVALID_CASE_STATUS",
                message=f"Invalid GCP support case status '{status}'.",
                recovery_hint="Use one of: ALL, open, in_progress, waiting_on_customer, resolved.",
                required_iam_roles=["roles/support.techSupportViewer"],
            )

        raw_cases = get_gcp_support_tickets(
            status=None if clean_status == "ALL" else clean_status
        )
        if clean_sev != "ALL":
            raw_cases = [c for c in raw_cases if c["severity"].upper() == clean_sev]

        validated = [GcpSupportTicketItem(**c) for c in raw_cases]
        return {
            "status": "ok",
            "org_id": load_settings().gcp_org_id,
            "report_month": month.strip(),
            "case_count": len(validated),
            "counts_by_severity": dict(Counter(c.severity for c in validated)),
            "counts_by_status": dict(Counter(c.status for c in validated)),
            "support_cases": [c.model_dump() for c in validated],
        }


def get_eos_resources_report(
    status_filter: str = "ALL",
    project_id: str | None = None,
) -> dict[str, Any]:
    """Audit GCP resources that are past End of Support (EOS), approaching EOS, or deprecated.

    Args:
        status_filter: Lifecycle filter: ``"ALL"``, ``"past_eos"``,
            ``"approaching_eos"``, or ``"deprecated"``.
        project_id: Optional GCP project ID filter.

    Returns:
        Dictionary containing validated :class:`EosResourceItem` entries sorted by
        urgency (``days_remaining`` ascending) along with risk roll-up counts, or a
        :class:`GuidedErrorResponse` on invalid arguments.

    Raises:
        Does not raise on validation errors; returns ``GuidedErrorResponse``.
    """
    with traced_operation(
        "tool.get_eos_resources_report",
        attributes={
            "cloud_ops.status_filter": status_filter,
            "gcp.project_id": project_id or "all",
        },
    ):
        clean_filter = (status_filter or "ALL").strip()
        if clean_filter.upper() == "ALL":
            clean_filter = "ALL"
        elif clean_filter.lower() in _VALID_EOS_STATUSES:
            clean_filter = clean_filter.lower()
        else:
            return _error_response(
                error_code="INVALID_EOS_STATUS_FILTER",
                message=f"Unsupported EOS status filter '{status_filter}'.",
                recovery_hint="Use one of: ALL, past_eos, approaching_eos, deprecated.",
            )

        clean_project, proj_err = _validate_project(project_id)
        if proj_err:
            return proj_err

        raw_eos = get_eos_resources(
            project_id=clean_project,
            status=None if clean_filter == "ALL" else clean_filter,
        )
        validated = sorted(
            (EosResourceItem(**e) for e in raw_eos),
            key=lambda item: item.days_remaining,
        )
        return {
            "status": "ok",
            "org_id": load_settings().gcp_org_id,
            "total_eos_resources": len(validated),
            "past_eos_count": sum(1 for r in validated if r.status == "past_eos"),
            "approaching_eos_count": sum(1 for r in validated if r.status == "approaching_eos"),
            "deprecated_count": sum(1 for r in validated if r.status == "deprecated"),
            "critical_risk_count": sum(1 for r in validated if r.risk_level == "critical"),
            "eos_resources": [r.model_dump() for r in validated],
        }
