"""GCP Service Health monitoring tool supporting mock and live Personalized Service Health API."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from agent.config import SUPPORTED_LANGUAGES, load_settings
from agent.data.synthetic_org import (
    ORG_METADATA,
    PROJECT_CATALOG,
    get_service_health_incidents,
)
from agent.observability.tracing import traced_operation
from agent.schemas import (
    GuidedErrorResponse,
    ServiceHealthIncident,
    ServiceHealthReport,
)

_PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
_REGION_RE = re.compile(r"^(global|all|us|eu|asia|[a-z]+-[a-z]+\d+(?:-[a-z])?)$")
_VALID_SEVERITIES: frozenset[str] = frozenset(
    {"ALL", "CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL"}
)
_KNOWN_PROJECTS: tuple[str, ...] = tuple(p["project_id"] for p in PROJECT_CATALOG)


def _error_response(
    *,
    error_code: str,
    message: str,
    recovery_hint: str,
    required_iam_roles: list[str] | None = None,
    docs_reference: str = "https://cloud.google.com/service-health/docs/overview",
) -> dict[str, Any]:
    return GuidedErrorResponse(
        error_code=error_code,
        message=message,
        recovery_hint=recovery_hint,
        required_iam_roles=required_iam_roles or [],
        docs_reference=docs_reference,
    ).model_dump()


def check_gcp_service_health(
    region: str = "global",
    severity: str = "ALL",
    project_id: str | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """Check active and recent Google Cloud Service Health incidents for the organization.

    Supports synthetic ``mock`` mode (Acme Cloud Corp dataset) and ``live`` mode
    using the public ``google.cloud.servicehealth_v1`` Personalized Service Health API.

    Args:
        region: Target GCP region (e.g., ``"us-central1"``, ``"asia-east1"``) or
            ``"global"`` for all regions.
        severity: Minimum or exact severity filter: ``"ALL"``, ``"critical"``,
            ``"high"``, ``"medium"``, ``"low"``, or ``"informational"``.
        project_id: Optional GCP project ID to scope incidents (e.g., ``"acme-prod-payments"``).
        language: Response language code (``"en"``, ``"zh-TW"``, or ``"zh-CN"``).

    Returns:
        A dictionary conforming to :class:`ServiceHealthReport`, or a
        :class:`GuidedErrorResponse` dictionary when validation or live GCP
        authentication/IAM permissions fail.

    Raises:
        Does not raise for expected validation, credential, or IAM failures;
        returns structured ``GuidedErrorResponse`` dictionaries instead.
    """
    with traced_operation(
        "tool.check_gcp_service_health",
        attributes={
            "gcp.region": region,
            "gcp.severity": severity,
            "gcp.project_id": project_id or "all",
            "cloud_ops.language": language,
        },
    ):
        clean_region = (region or "global").strip().lower()
        if not _REGION_RE.match(clean_region):
            return _error_response(
                error_code="INVALID_REGION",
                message=f"Invalid GCP region '{region}'.",
                recovery_hint=(
                    "Provide 'global' or a valid GCP region such as 'us-central1', "
                    "'us-east1', 'asia-east1', or 'europe-west1'."
                ),
            )

        clean_severity = (severity or "ALL").strip().upper()
        if clean_severity not in _VALID_SEVERITIES:
            return _error_response(
                error_code="INVALID_SEVERITY",
                message=f"Unsupported severity filter '{severity}'.",
                recovery_hint=(
                    "Use one of: ALL, critical, high, medium, low, informational."
                ),
            )

        if language not in SUPPORTED_LANGUAGES:
            return _error_response(
                error_code="UNSUPPORTED_LANGUAGE",
                message=f"Unsupported language '{language}'.",
                recovery_hint=f"Supported languages are: {', '.join(SUPPORTED_LANGUAGES)}.",
            )

        if project_id is not None:
            clean_project = project_id.strip()
            if not _PROJECT_ID_RE.match(clean_project):
                return _error_response(
                    error_code="INVALID_PROJECT_ID",
                    message=f"Invalid GCP project_id format: '{project_id}'.",
                    recovery_hint=(
                        "GCP project IDs must be 6-30 lowercase letters, digits, or hyphens "
                        f"starting with a letter. Known mock projects: {', '.join(_KNOWN_PROJECTS)}."
                    ),
                )
        else:
            clean_project = None

        runtime_settings = load_settings()

        if runtime_settings.mode == "live":
            return _query_live_service_health(
                org_id=runtime_settings.gcp_org_id,
                region=clean_region,
                severity=clean_severity,
                project_id=clean_project,
            )

        if clean_project and clean_project not in _KNOWN_PROJECTS:
            return _error_response(
                error_code="PROJECT_NOT_FOUND",
                message=f"Project '{clean_project}' was not found in organization '{runtime_settings.gcp_org_id}'.",
                recovery_hint=(
                    f"Select one of the organization's known projects: {', '.join(_KNOWN_PROJECTS)}, "
                    "or omit project_id to check organization-wide health."
                ),
            )

        raw_incidents = get_service_health_incidents(
            project_id=clean_project,
            include_resolved=True,
        )
        filtered: list[ServiceHealthIncident] = []
        for item in raw_incidents:
            if clean_region not in {"global", "all"}:
                regions_lower = [r.lower() for r in item.get("affected_regions", [])]
                if not any(
                    r == clean_region or r.startswith(clean_region) or r == "global"
                    for r in regions_lower
                ):
                    continue
            if clean_severity != "ALL" and item["severity"].upper() != clean_severity:
                continue
            filtered.append(ServiceHealthIncident(**item))

        active_incidents = [
            inc for inc in filtered if inc.status in {"active", "investigating"}
        ]
        if any(inc.severity == "critical" for inc in active_incidents):
            overall_status = "outage"
        elif active_incidents:
            overall_status = "degraded"
        else:
            overall_status = "healthy"

        report = ServiceHealthReport(
            org_id=runtime_settings.gcp_org_id or ORG_METADATA["org_id"],
            checked_at=datetime.now(UTC).isoformat(),
            overall_status=overall_status,
            active_incident_count=len(active_incidents),
            incidents=filtered,
            data_source="mock",
        )
        return report.model_dump()


def _query_live_service_health(
    *,
    org_id: str,
    region: str,
    severity: str,
    project_id: str | None,
) -> dict[str, Any]:
    """Query Google Cloud Personalized Service Health API in live mode."""
    target_project = project_id
    if not target_project:
        return _error_response(
            error_code="MISSING_PROJECT_ID_FOR_LIVE_HEALTH",
            message="Live Personalized Service Health queries require a target GCP project_id.",
            recovery_hint=(
                "Pass project_id='<your-gcp-project-id>' or set CLOUD_OPS_MODE=mock "
                "for synthetic organization testing."
            ),
            required_iam_roles=["roles/servicehealth.viewer"],
        )

    try:
        from google.cloud import servicehealth_v1

        client = servicehealth_v1.ServiceHealthClient()
        parent = f"projects/{target_project}/locations/global"
        events = client.list_events(request={"parent": parent})

        incidents: list[ServiceHealthIncident] = []
        for ev in events:
            state_name = str(getattr(ev, "state", "ACTIVE")).lower()
            mapped_status = "active" if "active" in state_name else "resolved"
            title = getattr(ev, "title", "") or "GCP Service Health Event"
            description = getattr(ev, "description", "") or title
            inc = ServiceHealthIncident(
                incident_id=getattr(ev, "name", "unknown").split("/")[-1],
                service=title[:64],
                severity="medium",
                status=mapped_status,  # type: ignore[arg-type]
                affected_regions=[region if region != "all" else "global"],
                impacted_projects=[target_project],
                started_at=str(getattr(ev, "start_time", datetime.now(UTC).isoformat())),
                updated_at=str(getattr(ev, "update_time", datetime.now(UTC).isoformat())),
                summary=description[:300],
                recommended_action="Monitor Personalized Service Health dashboard for live updates.",
            )
            if severity == "ALL" or inc.severity.upper() == severity:
                incidents.append(inc)

        active_count = sum(1 for i in incidents if i.status in {"active", "investigating"})
        return ServiceHealthReport(
            org_id=org_id,
            checked_at=datetime.now(UTC).isoformat(),
            overall_status="degraded" if active_count else "healthy",
            active_incident_count=active_count,
            incidents=incidents,
            data_source="live",
        ).model_dump()
    except Exception as exc:
        return _error_response(
            error_code="GCP_SERVICE_HEALTH_API_ERROR",
            message=f"Unable to query live Personalized Service Health API: {type(exc).__name__}.",
            recovery_hint=(
                "Verify Application Default Credentials (Workload Identity Federation or "
                "`gcloud auth application-default login`), enable `servicehealth.googleapis.com`, "
                "and grant `roles/servicehealth.viewer` to the read-only service account. "
                "Or set CLOUD_OPS_MODE=mock to use synthetic data."
            ),
            required_iam_roles=["roles/servicehealth.viewer"],
        )
