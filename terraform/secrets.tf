# =============================================================================
# Secret Manager Resources (Metadata Only — ZERO Secret Values in Terraform)
# =============================================================================
#
# Secret payloads MUST NEVER be hardcoded in Terraform files, *.tfvars, or
# Terraform state. After `terraform apply`, populate secret versions out-of-band:
#
#   printf '%s' "$GEMINI_KEY" | gcloud secrets versions add cloud-ops-gemini-api-key \
#     --project="<project_id>" --data-file=-
#
# Access (`roles/secretmanager.secretAccessor`) is granted ONLY per-secret and
# ONLY to the dedicated Cloud Run runtime Service Account — never to the
# read-only observer Service Account and never at project scope.
# =============================================================================

locals {
  managed_secrets = var.enable_secret_manager ? {
    gemini_api_key = {
      secret_id = "${var.service_name}-gemini-api-key"
      purpose   = "gemini-api-key"
    }
    integration_token = {
      secret_id = "${var.service_name}-integration-token"
      purpose   = "optional-integration-token"
    }
  } : {}
}

resource "google_secret_manager_secret" "agent_secrets" {
  for_each = local.managed_secrets

  project   = var.project_id
  secret_id = each.value.secret_id

  labels = merge(var.labels, {
    secret_purpose = each.value.purpose
  })

  replication {
    auto {}
  }

  depends_on = [google_project_service.required_apis]
}

# Least-privilege secretAccessor granted ONLY to the Cloud Run runtime SA
resource "google_secret_manager_secret_iam_member" "runtime_secret_accessor" {
  for_each = google_secret_manager_secret.agent_secrets

  project   = var.project_id
  secret_id = each.value.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.runtime.email}"
}
