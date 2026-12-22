"""GCP Organization resource scanner (with HITL for deep scans) and read-only IAM advisor."""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from google.adk.tools import ToolContext

from agent.config import RECOMMENDED_READONLY_IAM_ROLES, load_settings
from agent.data.synthetic_org import ORG_METADATA, PROJECT_CATALOG, get_org_resources
from agent.observability.tracing import traced_operation
from agent.schemas import (
    GcpResourceItem,
    GuidedErrorResponse,
    IamRoleRecommendation,
    IamSetupPlan,
    OrgScanReport,
)

_ORG_ID_RE = re.compile(r"^\d{6,20}$")
_PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
_KNOWN_PROJECTS: tuple[str, ...] = tuple(p["project_id"] for p in PROJECT_CATALOG)
_VALID_IAM_SCOPES: frozenset[str] = frozenset({"organization", "folder", "project"})


def _error_response(
    *,
    error_code: str,
    message: str,
    recovery_hint: str,
    required_iam_roles: list[str] | None = None,
    docs_reference: str = "https://cloud.google.com/asset-inventory/docs/overview",
) -> dict[str, Any]:
    return GuidedErrorResponse(
        error_code=error_code,
        message=message,
        recovery_hint=recovery_hint,
        required_iam_roles=required_iam_roles or [],
        docs_reference=docs_reference,
    ).model_dump()


def scan_gcp_org_resources(
    org_id: str | None = None,
    project_id: str | None = None,
    resource_type: str = "ALL",
    deep_scan: bool = False,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Scan GCP Organization resources across projects using Cloud Asset Inventory.

    Operates strictly in read-only mode. When ``deep_scan=True`` and an ADK
    ``tool_context`` is present, enforces Human-in-the-Loop (HITL) confirmation
    before scanning the entire organization.

    Args:
        org_id: Target numeric GCP organization ID (defaults to configured org ID).
        project_id: Optional GCP project ID to narrow the inventory scan.
        resource_type: Optional service/resource filter (e.g., ``"ALL"``, ``"GKE"``,
            ``"Cloud SQL"``, ``"GCE"``, ``"BigQuery"``, ``"GCS"``, ``"Cloud Run"``,
            ``"Cloud Functions"``, ``"VPC"``).
        deep_scan: When ``True``, requests HITL confirmation (if ``tool_context`` is
            available) before executing a comprehensive organization-wide deep scan.
        tool_context: Optional Google ADK :class:`ToolContext` injected automatically
            at runtime for HITL confirmation and session state updates.

    Returns:
        A dictionary conforming to :class:`OrgScanReport`, a pending/cancelled HITL
        status dictionary, or a :class:`GuidedErrorResponse` dictionary on invalid
        input or missing live credentials.

    Raises:
        Does not raise for expected validation, credential, or IAM failures;
        returns structured ``GuidedErrorResponse`` dictionaries instead.
    """
    runtime_settings = load_settings()
    resolved_org_id = (org_id or runtime_settings.gcp_org_id or ORG_METADATA["org_id"]).strip()

    with traced_operation(
        "tool.scan_gcp_org_resources",
        attributes={
            "gcp.org_id": resolved_org_id,
            "gcp.project_id": project_id or "all",
            "gcp.resource_type": resource_type,
            "cloud_ops.deep_scan": deep_scan,
        },
    ):
        if not _ORG_ID_RE.match(resolved_org_id):
            return _error_response(
                error_code="INVALID_ORG_ID",
                message=f"Invalid GCP organization ID '{resolved_org_id}'.",
                recovery_hint=(
                    "GCP Organization IDs must be numeric (6-20 digits), e.g., '123456789012'."
                ),
            )

        clean_project: str | None = None
        if project_id is not None:
            clean_project = project_id.strip()
            if not _PROJECT_ID_RE.match(clean_project):
                return _error_response(
                    error_code="INVALID_PROJECT_ID",
                    message=f"Invalid GCP project_id format: '{project_id}'.",
                    recovery_hint=(
                        "Provide a valid 6-30 character lowercase GCP project ID "
                        f"(known mock projects: {', '.join(_KNOWN_PROJECTS)})."
                    ),
                )

        # Enforce Human-in-the-Loop confirmation for organization-wide deep scans.
        if deep_scan and tool_context is not None:
            confirmation = tool_context.tool_confirmation
            if confirmation is None:
                tool_context.request_confirmation(
                    hint=(
                        f"Approve read-only deep organization asset scan across GCP Org "
                        f"'{resolved_org_id}' (project_id={clean_project or 'ALL'}, "
                        f"resource_type={resource_type})?"
                    ),
                    payload={
                        "action": "scan_gcp_org_resources",
                        "org_id": resolved_org_id,
                        "project_id": clean_project,
                        "resource_type": resource_type,
                        "deep_scan": True,
                    },
                )
                return {
                    "status": "pending_confirmation",
                    "action": "scan_gcp_org_resources",
                    "org_id": resolved_org_id,
                    "deep_scan": True,
                    "message": (
                        "Human-in-the-loop approval requested before executing a full "
                        "organization-wide deep asset scan."
                    ),
                }
            if not confirmation.confirmed:
                return {
                    "status": "cancelled",
                    "action": "scan_gcp_org_resources",
                    "org_id": resolved_org_id,
                    "deep_scan": True,
                    "message": "Organization deep scan was declined by the reviewer.",
                    "recovery_hint": (
                        "Re-run with deep_scan=False for a standard scoped scan or "
                        "approve when ready."
                    ),
                }

        if runtime_settings.mode == "live":
            return _scan_live_org_assets(
                org_id=resolved_org_id,
                org_name=runtime_settings.org_display_name,
                project_id=clean_project,
                resource_type=resource_type,
            )

        if clean_project and clean_project not in _KNOWN_PROJECTS:
            return _error_response(
                error_code="PROJECT_NOT_FOUND",
                message=f"Project '{clean_project}' does not exist in Acme Cloud Corp inventory.",
                recovery_hint=(
                    f"Use one of: {', '.join(_KNOWN_PROJECTS)}, or omit project_id to scan all projects."
                ),
            )

        service_filter = None if (not resource_type or resource_type.upper() == "ALL") else resource_type.strip()
        raw_items = get_org_resources(project_id=clean_project, service=service_filter)
        items = [GcpResourceItem(**row) for row in raw_items]

        counts_by_service = dict(Counter(item.service for item in items))
        counts_by_project = dict(Counter(item.project_id for item in items))
        projects_scanned = (
            [clean_project]
            if clean_project
            else sorted({p["project_id"] for p in PROJECT_CATALOG})
        )
        total_cost = round(sum(item.monthly_cost_usd for item in items), 2)

        if tool_context is not None:
            tool_context.state["app:org_id"] = resolved_org_id

        report = OrgScanReport(
            org_id=resolved_org_id,
            org_name=runtime_settings.org_display_name or ORG_METADATA["org_name"],
            scanned_at=datetime.now(UTC).isoformat(),
            projects_scanned=projects_scanned,
            total_resources=len(items),
            total_monthly_cost_usd=total_cost,
            counts_by_service=counts_by_service,
            counts_by_project=counts_by_project,
            resources=items,
            data_source="mock",
        )
        result = report.model_dump()
        result["deep_scan"] = deep_scan
        return result


def _scan_live_org_assets(
    *,
    org_id: str,
    org_name: str,
    project_id: str | None,
    resource_type: str,
) -> dict[str, Any]:
    """Enumerate resources via Google Cloud Asset Inventory API in live mode."""
    try:
        from google.cloud import asset_v1

        client = asset_v1.AssetServiceClient()
        scope = f"projects/{project_id}" if project_id else f"organizations/{org_id}"
        request: dict[str, Any] = {"scope": scope, "page_size": 100}
        if resource_type and resource_type.upper() != "ALL":
            request["query"] = resource_type

        resources: list[GcpResourceItem] = []
        for asset in client.search_all_resources(request=request):
            proj = (getattr(asset, "project", "") or "unknown").split("/")[-1]
            asset_type = getattr(asset, "asset_type", "unknown.googleapis.com/Asset")
            service_name = asset_type.split(".")[0].upper()
            resources.append(
                GcpResourceItem(
                    resource_id=getattr(asset, "name", "unknown"),
                    name=getattr(asset, "display_name", "") or getattr(asset, "name", "").split("/")[-1],
                    project_id=proj,
                    service=service_name,
                    resource_type=asset_type,
                    location=getattr(asset, "location", "global") or "global",
                    environment="production",
                    status=getattr(asset, "state", "ACTIVE") or "ACTIVE",
                    version="N/A",
                    monthly_cost_usd=0.0,
                    owner_team="Unassigned",
                    labels=dict(getattr(asset, "labels", {}) or {}),
                )
            )

        counts_by_service = dict(Counter(r.service for r in resources))
        counts_by_project = dict(Counter(r.project_id for r in resources))
        return OrgScanReport(
            org_id=org_id,
            org_name=org_name,
            scanned_at=datetime.now(UTC).isoformat(),
            projects_scanned=sorted(counts_by_project.keys()),
            total_resources=len(resources),
            total_monthly_cost_usd=0.0,
            counts_by_service=counts_by_service,
            counts_by_project=counts_by_project,
            resources=resources,
            data_source="live",
        ).model_dump()
    except Exception as exc:
        return _error_response(
            error_code="GCP_ASSET_INVENTORY_ERROR",
            message=f"Unable to scan live GCP Cloud Asset Inventory: {type(exc).__name__}.",
            recovery_hint=(
                "Enable `cloudasset.googleapis.com`, configure Workload Identity Federation "
                "or ADC (`gcloud auth application-default login`), and grant "
                "`roles/cloudasset.viewer` and `roles/browser` at the organization level. "
                "Or set CLOUD_OPS_MODE=mock for synthetic Acme Cloud Corp data."
            ),
            required_iam_roles=["roles/cloudasset.viewer", "roles/browser"],
        )


def recommend_readonly_iam_roles(
    scope: str = "organization",
    org_id: str = "123456789012",
    service_account_email: str = "cloud-ops-readonly-sa@acme-prod-core.iam.gserviceaccount.com",
) -> dict[str, Any]:
    """Generate a least-privilege read-only GCP IAM onboarding plan for the Cloud Ops Agent.

    Returns all 8 recommended predefined read-only GCP IAM roles with their
    justification, read-only security guarantees, copy-pasteable ``gcloud`` CLI
    commands, and Terraform IaC reference (``terraform/iam.tf``).

    Args:
        scope: Target IAM binding scope (``"organization"``, ``"folder"``, or ``"project"``).
        org_id: Target numeric GCP organization ID (default ``"123456789012"``).
        service_account_email: Dedicated read-only service account email address
            (uses Workload Identity Federation — never static JSON keys).

    Returns:
        A dictionary conforming to :class:`IamSetupPlan`, or a
        :class:`GuidedErrorResponse` dictionary if parameters are invalid.

    Raises:
        Does not raise on validation errors; returns ``GuidedErrorResponse``.
    """
    with traced_operation(
        "tool.recommend_readonly_iam_roles",
        attributes={
            "gcp.iam_scope": scope,
            "gcp.org_id": org_id,
        },
    ):
        clean_scope = (scope or "organization").strip().lower()
        if clean_scope not in _VALID_IAM_SCOPES:
            return _error_response(
                error_code="INVALID_IAM_SCOPE",
                message=f"Unsupported IAM binding scope '{scope}'.",
                recovery_hint="Use one of: 'organization', 'folder', or 'project'.",
                docs_reference="https://cloud.google.com/iam/docs/granting-changing-revoking-access",
            )

        clean_org = (org_id or "").strip()
        if not _ORG_ID_RE.match(clean_org):
            return _error_response(
                error_code="INVALID_ORG_ID",
                message=f"Invalid GCP organization ID '{org_id}'.",
                recovery_hint="Provide a numeric 6-20 digit GCP Organization ID (e.g., '123456789012').",
                docs_reference="https://cloud.google.com/resource-manager/docs/creating-managing-organization",
            )

        clean_sa = (service_account_email or "").strip()
        if not _EMAIL_RE.match(clean_sa):
            return _error_response(
                error_code="INVALID_SERVICE_ACCOUNT_EMAIL",
                message=f"Invalid service account email '{service_account_email}'.",
                recovery_hint=(
                    "Use a valid GCP service account email, e.g., "
                    "'cloud-ops-readonly-sa@acme-prod-core.iam.gserviceaccount.com'."
                ),
                docs_reference="https://cloud.google.com/iam/docs/service-account-overview",
            )

        role_models = [IamRoleRecommendation(**entry) for entry in RECOMMENDED_READONLY_IAM_ROLES]
        commands: list[str] = []
        for entry in role_models:
            if entry.scope == "billing_account":
                commands.append(
                    "gcloud billing accounts add-iam-policy-binding "
                    f"{ORG_METADATA['billing_account_id']} "
                    f"--member=\"serviceAccount:{clean_sa}\" "
                    f"--role=\"{entry.role}\""
                )
            elif clean_scope == "project":
                commands.append(
                    "gcloud projects add-iam-policy-binding <PROJECT_ID> "
                    f"--member=\"serviceAccount:{clean_sa}\" "
                    f"--role=\"{entry.role}\""
                )
            elif clean_scope == "folder":
                commands.append(
                    "gcloud resource-manager folders add-iam-policy-binding <FOLDER_ID> "
                    f"--member=\"serviceAccount:{clean_sa}\" "
                    f"--role=\"{entry.role}\""
                )
            else:
                commands.append(
                    f"gcloud organizations add-iam-policy-binding {clean_org} "
                    f"--member=\"serviceAccount:{clean_sa}\" "
                    f"--role=\"{entry.role}\""
                )

        plan = IamSetupPlan(
            org_id=clean_org,
            service_account_email=clean_sa,
            authentication_best_practice=(
                "Attach this dedicated read-only Service Account directly to Cloud Run / "
                "GKE Workload Identity Federation (or short-lived impersonated ADC tokens). "
                "NEVER export or commit static Service Account JSON keys."
            ),
            roles=role_models,
            gcloud_commands=commands,
            terraform_reference="terraform/iam.tf",
        )
        return plan.model_dump()
