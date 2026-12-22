"""Shared Pydantic v2 schemas for Cloud Ops Multi-Agent tools and outputs.

Every model provides explicit field descriptions so Google ADK and LLM function
calling receive crisp JSON schemas and structured output contracts.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Standardized Guided Error Response
# ---------------------------------------------------------------------------


class GuidedErrorResponse(BaseModel):
    """Actionable error payload returned when a tool encounters an auth, IAM, or API failure."""

    status: Literal["error"] = Field(
        default="error",
        description="Always 'error' to signal a structured recoverable tool failure.",
    )
    error_code: str = Field(
        ...,
        description="Machine-readable error code (e.g., PERMISSION_DENIED, INVALID_PROJECT_ID, API_UNAVAILABLE).",
    )
    message: str = Field(
        ...,
        description="Clear, human-readable explanation of what failed without leaking secrets.",
    )
    recovery_hint: str = Field(
        ...,
        description="Concrete step-by-step remediation instructions the operator can act on.",
    )
    required_iam_roles: list[str] = Field(
        default_factory=list,
        description="Least-privilege read-only GCP IAM roles required to resolve permission issues.",
    )
    docs_reference: str = Field(
        default="https://cloud.google.com/iam/docs/understanding-roles",
        description="Public Google Cloud documentation URL for further troubleshooting.",
    )


# ---------------------------------------------------------------------------
# GCP Service Health Monitoring
# ---------------------------------------------------------------------------


class ServiceHealthIncident(BaseModel):
    """A single GCP Service Health incident or advisory."""

    incident_id: str = Field(..., description="Unique identifier for the service health event.")
    service: str = Field(..., description="Affected Google Cloud service name (e.g., Compute Engine, Cloud SQL).")
    severity: Literal["critical", "high", "medium", "low", "informational"] = Field(
        ..., description="Severity classification of the incident."
    )
    status: Literal["active", "investigating", "mitigated", "resolved"] = Field(
        ..., description="Current lifecycle state of the incident."
    )
    affected_regions: list[str] = Field(
        default_factory=list,
        description="List of affected GCP regions or 'global'.",
    )
    impacted_projects: list[str] = Field(
        default_factory=list,
        description="Organization project IDs impacted by this incident.",
    )
    started_at: str = Field(..., description="ISO-8601 UTC timestamp when the incident started.")
    updated_at: str = Field(..., description="ISO-8601 UTC timestamp of the latest update.")
    summary: str = Field(..., description="Concise summary of customer-visible impact.")
    recommended_action: str = Field(
        ..., description="Immediate mitigation or monitoring guidance for cloud ops engineers."
    )


class ServiceHealthReport(BaseModel):
    """Aggregated GCP Service Health report across the organization."""

    org_id: str = Field(..., description="Target GCP organization ID.")
    checked_at: str = Field(..., description="ISO-8601 UTC timestamp when the health check ran.")
    overall_status: Literal["healthy", "degraded", "outage"] = Field(
        ..., description="Overall health posture derived from active incidents."
    )
    active_incident_count: int = Field(
        ..., ge=0, description="Number of currently active or investigating incidents."
    )
    incidents: list[ServiceHealthIncident] = Field(
        default_factory=list,
        description="Detailed list of active and recent incidents matching the query.",
    )
    data_source: Literal["mock", "live"] = Field(
        default="mock", description="Whether the data was sourced from synthetic mock data or live GCP APIs."
    )


# ---------------------------------------------------------------------------
# Organization Asset Scanning & Read-Only IAM Guidance
# ---------------------------------------------------------------------------


class GcpResourceItem(BaseModel):
    """Represents a single discovered GCP cloud resource."""

    resource_id: str = Field(..., description="Unique resource identifier or full asset name.")
    name: str = Field(..., description="Human-readable resource name.")
    project_id: str = Field(..., description="Owning GCP project ID.")
    service: str = Field(
        ...,
        description="GCP service category (GCE, GKE, Cloud SQL, BigQuery, Cloud Run, GCS, Cloud Functions, VPC).",
    )
    resource_type: str = Field(
        ..., description="Cloud Asset Inventory type (e.g., compute.googleapis.com/Instance)."
    )
    location: str = Field(..., description="GCP region, zone, or multi-region location.")
    environment: Literal["production", "staging", "analytics", "development"] = Field(
        ..., description="Workload environment tier."
    )
    status: str = Field(..., description="Current operational state (e.g., RUNNING, ACTIVE, READY).")
    version: str = Field(
        default="N/A",
        description="Runtime, engine, or cluster version (e.g., PostgreSQL 14, GKE 1.29, Python 3.9).",
    )
    monthly_cost_usd: float = Field(
        ..., ge=0.0, description="Estimated monthly run-rate cost in USD."
    )
    owner_team: str = Field(..., description="Fictional internal engineering team owning the resource.")
    labels: dict[str, str] = Field(
        default_factory=dict, description="Resource labels used for cost allocation and governance."
    )


class OrgScanReport(BaseModel):
    """Multi-project GCP Organization asset inventory summary."""

    org_id: str = Field(..., description="Target GCP organization ID.")
    org_name: str = Field(..., description="Organization display name.")
    scanned_at: str = Field(..., description="ISO-8601 UTC timestamp of the inventory scan.")
    projects_scanned: list[str] = Field(
        default_factory=list, description="List of GCP project IDs included in the scan."
    )
    total_resources: int = Field(..., ge=0, description="Total number of resources discovered.")
    total_monthly_cost_usd: float = Field(
        ..., ge=0.0, description="Total estimated monthly spend across discovered resources in USD."
    )
    counts_by_service: dict[str, int] = Field(
        default_factory=dict, description="Breakdown of resource counts keyed by GCP service."
    )
    counts_by_project: dict[str, int] = Field(
        default_factory=dict, description="Breakdown of resource counts keyed by project ID."
    )
    resources: list[GcpResourceItem] = Field(
        default_factory=list, description="Detailed resource inventory items."
    )
    data_source: Literal["mock", "live"] = Field(
        default="mock", description="Whether the scan came from synthetic mock data or live Cloud Asset API."
    )


class IamRoleRecommendation(BaseModel):
    """A single recommended least-privilege read-only IAM role."""

    role: str = Field(..., description="Predefined GCP IAM role ID (e.g., roles/cloudasset.viewer).")
    scope: Literal["organization", "folder", "project", "billing_account"] = Field(
        ..., description="Recommended binding level for the IAM role."
    )
    purpose: str = Field(..., description="Why the Cloud Ops Agent needs this read-only role.")
    readonly_guarantee: str = Field(
        ..., description="Explanation of why this role grants zero write or destructive permissions."
    )


class IamSetupPlan(BaseModel):
    """Read-only Service Account and IAM onboarding guide for a GCP Organization."""

    org_id: str = Field(..., description="Target GCP organization ID.")
    service_account_email: str = Field(
        ...,
        description="Recommended dedicated read-only service account email (uses Workload Identity, no JSON keys).",
    )
    authentication_best_practice: str = Field(
        ...,
        description="Guidance emphasizing Workload Identity Federation or attached Cloud Run SA instead of JSON keys.",
    )
    roles: list[IamRoleRecommendation] = Field(
        default_factory=list, description="Ordered list of least-privilege read-only IAM roles."
    )
    gcloud_commands: list[str] = Field(
        default_factory=list,
        description="Copy-pasteable gcloud CLI commands to bind the read-only roles safely.",
    )
    terraform_reference: str = Field(
        default="terraform/iam.tf",
        description="Relative repository path to the Terraform IaC module implementing this setup.",
    )


# ---------------------------------------------------------------------------
# Daily Cloud Digest (New Features, Optimization, Maintenance)
# ---------------------------------------------------------------------------


class NewFeatureItem(BaseModel):
    """A newly released or updated GCP product feature relevant to the organization."""

    feature_id: str = Field(..., description="Unique identifier for the product announcement.")
    release_date: str = Field(..., description="Publication date (YYYY-MM-DD).")
    service: str = Field(..., description="GCP product or service name.")
    title: str = Field(..., description="Short headline of the new feature or release.")
    release_stage: Literal["GA", "Preview"] = Field(
        ..., description="Public release maturity stage."
    )
    relevance_summary: str = Field(
        ..., description="How this feature benefits the organization's existing workloads."
    )
    applicable_projects: list[str] = Field(
        default_factory=list, description="Organization projects that can adopt this feature."
    )
    docs_url: str = Field(..., description="Public Google Cloud documentation or release notes URL.")


class OptimizationRecommendation(BaseModel):
    """A concrete FinOps, reliability, or performance optimization recommendation."""

    recommendation_id: str = Field(..., description="Unique recommendation identifier.")
    project_id: str = Field(..., description="Target GCP project ID.")
    resource_name: str = Field(..., description="Target resource name.")
    service: str = Field(..., description="GCP service category.")
    category: Literal["cost", "performance", "security", "reliability"] = Field(
        ..., description="Optimization pillar."
    )
    priority: Literal["P1", "P2", "P3"] = Field(
        ..., description="Action priority (P1 = highest impact)."
    )
    estimated_monthly_savings_usd: float = Field(
        ..., ge=0.0, description="Projected monthly cost reduction in USD."
    )
    summary: str = Field(..., description="Short description of the inefficiency detected.")
    recommended_action: str = Field(
        ..., description="Concrete engineering change to realize the optimization."
    )


class MaintenanceNotice(BaseModel):
    """An upcoming GCP planned maintenance or upgrade window."""

    notice_id: str = Field(..., description="Unique maintenance notice identifier.")
    service: str = Field(..., description="GCP service undergoing maintenance.")
    project_id: str = Field(..., description="Impacted project ID.")
    resource_name: str = Field(..., description="Specific resource scheduled for maintenance.")
    location: str = Field(..., description="GCP region or zone.")
    window_start: str = Field(..., description="ISO-8601 UTC start of the maintenance window.")
    window_end: str = Field(..., description="ISO-8601 UTC end of the maintenance window.")
    expected_impact: Literal["none", "brief_restart", "read_only_failover", "downtime_possible"] = (
        Field(..., description="Expected workload disruption level.")
    )
    description: str = Field(..., description="Details of the maintenance event.")
    preparation_steps: str = Field(..., description="Recommended pre-maintenance checklist.")


class DailyDigestReport(BaseModel):
    """Daily GCP cloud operations digest covering new features, optimizations, and maintenance."""

    org_id: str = Field(..., description="Target GCP organization ID.")
    digest_date: str = Field(..., description="Digest date (YYYY-MM-DD).")
    new_features: list[NewFeatureItem] = Field(
        default_factory=list, description="Curated GCP product updates relevant to current inventory."
    )
    optimizations: list[OptimizationRecommendation] = Field(
        default_factory=list, description="Active resource optimization recommendations."
    )
    total_potential_monthly_savings_usd: float = Field(
        ..., ge=0.0, description="Sum of estimated monthly USD savings across recommendations."
    )
    maintenance_notices: list[MaintenanceNotice] = Field(
        default_factory=list, description="Upcoming scheduled maintenance events."
    )
    executive_summary: str = Field(
        ..., description="Concise daily briefing highlighting top priorities."
    )


# ---------------------------------------------------------------------------
# Monthly Operations Reporting (Tickets, Support Cases, EOS, PPTX Artifact)
# ---------------------------------------------------------------------------


class InternalTicketItem(BaseModel):
    """An internal cloud provisioning, access, or infrastructure change ticket."""

    ticket_id: str = Field(..., description="Internal ITSM/Jira ticket ID (e.g., OPS-2401).")
    requester_name: str = Field(..., description="Fictional requester full name.")
    team: str = Field(..., description="Fictional engineering or business team.")
    action_type: Literal["provision", "modify", "decommission", "access", "firewall", "quota"] = (
        Field(..., description="Category of infrastructure request.")
    )
    resource_type: str = Field(..., description="Target GCP resource type (e.g., GKE Node Pool, Cloud SQL).")
    project_id: str = Field(..., description="Target GCP project ID.")
    status: Literal["completed", "in_progress", "pending_approval", "rejected"] = Field(
        ..., description="Current ticket fulfillment status."
    )
    requested_date: str = Field(..., description="Date ticket was opened (YYYY-MM-DD).")
    summary: str = Field(..., description="Concise description of what was requested and done.")


class GcpSupportTicketItem(BaseModel):
    """A Google Cloud Customer Care support case."""

    case_id: str = Field(..., description="Synthetic GCP support case ID (e.g., CASE-884120).")
    severity: Literal["P1", "P2", "P3", "P4"] = Field(
        ..., description="GCP support priority level."
    )
    service: str = Field(..., description="Primary GCP service associated with the case.")
    status: Literal["open", "in_progress", "waiting_on_customer", "resolved"] = Field(
        ..., description="Current case resolution state."
    )
    project_id: str = Field(..., description="Affected GCP project ID.")
    opened_date: str = Field(..., description="Date case was opened (YYYY-MM-DD).")
    summary: str = Field(..., description="Problem statement and customer impact.")
    resolution_note: str = Field(
        ..., description="Latest Google Cloud Support update or final root-cause resolution."
    )


class EosResourceItem(BaseModel):
    """A GCP resource past or approaching End of Support (EOS) or deprecation."""

    resource_name: str = Field(..., description="Name of the resource requiring upgrade or migration.")
    project_id: str = Field(..., description="Owning GCP project ID.")
    service: str = Field(..., description="GCP service (e.g., GKE, Cloud SQL, Cloud Functions, GCE).")
    current_version: str = Field(..., description="Currently deployed runtime, DB engine, or OS version.")
    eos_date: str = Field(..., description="End of Support date (YYYY-MM-DD).")
    status: Literal["past_eos", "approaching_eos", "deprecated"] = Field(
        ..., description="EOS lifecycle urgency classification."
    )
    days_remaining: int = Field(
        ...,
        description="Days until EOS date; negative integer means already past End of Support.",
    )
    recommended_target: str = Field(
        ..., description="Supported target version or replacement architecture."
    )
    risk_level: Literal["critical", "high", "medium", "low"] = Field(
        ..., description="Operational and security risk severity if left unaddressed."
    )


class MonthlyReportPayload(BaseModel):
    """Complete structured data bundle used to render the monthly executive PPTX deck."""

    org_id: str = Field(..., description="Target GCP organization ID.")
    org_name: str = Field(..., description="Organization display name.")
    report_month: str = Field(..., description="Reporting month in YYYY-MM format (e.g., 2026-11).")
    generated_at: str = Field(..., description="ISO-8601 UTC timestamp of payload compilation.")
    language: Literal["en", "zh-TW", "zh-CN"] = Field(
        default="en", description="Target language for slide narrative and labels."
    )
    service_health: ServiceHealthReport = Field(
        ..., description="Service health incidents summary for the reporting period."
    )
    org_scan: OrgScanReport = Field(
        ..., description="Multi-project resource inventory and cost snapshot."
    )
    optimizations: list[OptimizationRecommendation] = Field(
        default_factory=list, description="Top cost and reliability optimization opportunities."
    )
    internal_tickets: list[InternalTicketItem] = Field(
        default_factory=list, description="Monthly internal provisioning and change tickets."
    )
    gcp_support_tickets: list[GcpSupportTicketItem] = Field(
        default_factory=list, description="Monthly Google Cloud Customer Care support cases."
    )
    eos_resources: list[EosResourceItem] = Field(
        default_factory=list, description="Resources past or approaching End of Support."
    )
    kpi_summary: dict[str, Any] = Field(
        default_factory=dict,
        description="Roll-up KPI metrics (total resources, spend, savings, ticket counts, EOS counts).",
    )


class MonthlyReportArtifact(BaseModel):
    """Output descriptor returned after generating a monthly executive PowerPoint deck."""

    status: Literal["success", "pending_confirmation", "error"] = Field(
        default="success", description="Generation status."
    )
    report_month: str = Field(..., description="Reporting month covered by the deck (YYYY-MM).")
    language: Literal["en", "zh-TW", "zh-CN"] = Field(
        default="en", description="Language used in the generated presentation."
    )
    pptx_path: str = Field(
        ..., description="Relative path to the generated .pptx file inside output/."
    )
    slide_count: int = Field(..., ge=1, description="Total number of slides in the deck.")
    chart_paths: list[str] = Field(
        default_factory=list,
        description="Relative paths to rendered matplotlib PNG charts embedded in the deck.",
    )
    kpi_summary: dict[str, Any] = Field(
        default_factory=dict,
        description="Key executive metrics highlighted on the title and KPI slides.",
    )


# ---------------------------------------------------------------------------
# Observability & Intent-to-Outcome Verification
# ---------------------------------------------------------------------------


class IntentOutcomeRecord(BaseModel):
    """Structured telemetry record verifying whether the agent satisfied the user's intent."""

    trace_id: str = Field(..., description="OpenTelemetry trace ID (hex string) linking all spans.")
    session_id: str = Field(..., description="ADK session identifier.")
    agent_name: str = Field(..., description="Name of the root or sub-agent handling the turn.")
    user_intent: str = Field(
        ..., description="Classified user intent (e.g., health_check, org_scan, daily_digest, monthly_report, iam_guidance)."
    )
    outcome_status: Literal["success", "partial", "blocked_hitl", "error"] = Field(
        ..., description="Final execution outcome for the user turn."
    )
    intent_matched: bool = Field(
        ..., description="Whether the observed tool calls and response matched the declared user intent."
    )
    tools_invoked: list[str] = Field(
        default_factory=list, description="Ordered list of tool names executed during the turn."
    )
    latency_ms: float = Field(..., ge=0.0, description="End-to-end turn execution latency in milliseconds.")
    notes: str = Field(
        default="", description="Optional diagnostic notes, error codes, or verification remarks."
    )
