# =============================================================================
# Least-Privilege IAM Configuration for Cloud Ops ADK Agent
# =============================================================================
#
# SECURITY PRINCIPLE — STRICT READ-ONLY ACCESS & ZERO STATIC KEYS:
#
# 1. Zero Write / Admin Roles:
#    This agent is an observability, governance, and reporting copilot. It MUST
#    NEVER mutate cloud infrastructure, modify IAM policies, create/delete VMs,
#    alter billing accounts, or touch customer data payloads. Accordingly, ZERO
#    write, editor, owner, or admin roles (e.g., roles/editor, roles/owner,
#    roles/compute.admin, roles/iam.securityAdmin) are granted anywhere in this
#    module.
#
# 2. Separation of Duties (Two Dedicated Service Accounts):
#    - `cloud-ops-readonly-sa` (var.service_account_id): Holds ONLY the 8
#      read-only GCP viewer roles across organization/project scopes. It has NO
#      Secret Manager access and NO write permissions.
#    - `cloud-ops-runtime-sa` (var.runtime_service_account_id): Attached to the
#      Cloud Run v2 service. Holds ONLY runtime telemetry permissions (Cloud
#      Logging, Cloud Trace, Cloud Monitoring metric writer), per-secret
#      Secret Manager access (see secrets.tf), and scoped impersonation
#      (`roles/iam.serviceAccountTokenCreator`) onto `cloud-ops-readonly-sa`.
#
# 3. Zero Service Account JSON Keys (Workload Identity / Attached SA Only):
#    This configuration intentionally NEVER defines `google_service_account_key`.
#    In production on Cloud Run, GKE, or CI/CD, credentials are obtained via the
#    attached runtime Service Account metadata server, short-lived IAM
#    impersonation tokens, or Workload Identity Federation — eliminating static
#    key leakage and manual rotation risk.
# =============================================================================

locals {
  readonly_iam_roles = {
    "roles/cloudasset.viewer" = {
      scope       = "organization_and_project"
      purpose     = "Enumerate multi-project GCP resource inventory and asset metadata via Cloud Asset Inventory."
      read_only   = true
      why_minimal = "Metadata-only visibility; cannot read object/database payloads or mutate any resource."
    }
    "roles/browser" = {
      scope       = "organization_and_project"
      purpose     = "Traverse organization, folder, and project hierarchy structure."
      read_only   = true
      why_minimal = "Lists resource hierarchy containers without granting access to workloads or IAM mutations."
    }
    "roles/recommender.viewer" = {
      scope       = "organization_and_project"
      purpose     = "Read Active Assist cost, rightsizing, IAM, and reliability optimization recommendations."
      read_only   = true
      why_minimal = "Cannot apply or dismiss recommendations; strictly observational."
    }
    "roles/servicehealth.viewer" = {
      scope       = "organization_and_project"
      purpose     = "Query Personalized Service Health incidents and planned maintenance notices."
      read_only   = true
      why_minimal = "Read-only access to Google Cloud operational health events."
    }
    "roles/monitoring.viewer" = {
      scope       = "organization_and_project"
      purpose     = "Read Cloud Monitoring metrics, uptime checks, and alerting policies for health diagnostics."
      read_only   = true
      why_minimal = "Cannot modify alert policies, dashboards, or metric descriptors."
    }
    "roles/billing.viewer" = {
      scope       = "organization_and_project"
      purpose     = "Read billing metadata and cost insights to contextualize savings recommendations."
      read_only   = true
      why_minimal = "Cannot alter billing accounts, budgets, or project billing links."
    }
    "roles/support.techSupportViewer" = {
      scope       = "organization_and_project"
      purpose     = "Read Google Cloud Support cases for monthly operational review synthesis."
      read_only   = true
      why_minimal = "Cannot open, escalate, comment on, or close support cases."
    }
    "roles/securitycenter.findingsViewer" = {
      scope       = "organization_and_project"
      purpose     = "Read Security Command Center findings and deprecation/risk posture signals."
      read_only   = true
      why_minimal = "Cannot mute findings, change security marks, or alter SCC configuration."
    }
  }

  runtime_telemetry_roles = toset([
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/cloudtrace.agent",
  ])
}

# Dedicated Read-Only Inspection Service Account (NO static JSON key created)
resource "google_service_account" "readonly" {
  project      = var.project_id
  account_id   = var.service_account_id
  display_name = "Cloud Ops Agent Read-Only Observer"
  description  = "Strictly read-only Service Account for multi-project GCP inspection. Never create static JSON keys; authenticate via attached Cloud Run SA / Workload Identity Federation."

  depends_on = [google_project_service.required_apis]
}

# Dedicated Cloud Run Runtime Service Account (attached to Cloud Run v2)
resource "google_service_account" "runtime" {
  project      = var.project_id
  account_id   = var.runtime_service_account_id
  display_name = "Cloud Ops Agent Runtime Service Account"
  description  = "Attached to Cloud Run v2 for running the Cloud Ops ADK Agent. Granted only telemetry writers, scoped Secret Manager access, and short-lived impersonation of the read-only SA."

  depends_on = [google_project_service.required_apis]
}

# Allow the Cloud Run runtime SA to mint short-lived tokens for the read-only SA
# instead of ever exporting or mounting static JSON key files.
resource "google_service_account_iam_member" "runtime_impersonates_readonly" {
  service_account_id = google_service_account.readonly.name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "serviceAccount:${google_service_account.runtime.email}"

  depends_on = [google_project_service.required_apis]
}

# Organization-level least-privilege read-only IAM bindings
resource "google_organization_iam_member" "readonly_org_bindings" {
  for_each = var.enable_org_iam_bindings ? local.readonly_iam_roles : {}

  org_id = var.organization_id
  role   = each.key
  member = "serviceAccount:${google_service_account.readonly.email}"
}

# Project-level least-privilege read-only IAM bindings (ensures baseline project visibility
# even when organization-level bindings are disabled for scoped pilots)
resource "google_project_iam_member" "readonly_project_bindings" {
  for_each = local.readonly_iam_roles

  project = var.project_id
  role    = each.key
  member  = "serviceAccount:${google_service_account.readonly.email}"
}

# Minimal observability & telemetry roles for the Cloud Run runtime SA
resource "google_project_iam_member" "runtime_telemetry_bindings" {
  for_each = local.runtime_telemetry_roles

  project = var.project_id
  role    = each.key
  member  = "serviceAccount:${google_service_account.runtime.email}"
}
