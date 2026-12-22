output "readonly_service_account_email" {
  description = "Email address of the dedicated strictly read-only GCP inspection Service Account (no static JSON keys)."
  value       = google_service_account.readonly.email
}

output "runtime_service_account_email" {
  description = "Email address of the dedicated Cloud Run v2 runtime Service Account."
  value       = google_service_account.runtime.email
}

output "cloud_run_service_uri" {
  description = "HTTPS endpoint URI of the deployed Cloud Ops ADK Agent Cloud Run v2 service."
  value       = google_cloud_run_v2_service.cloud_ops_agent.uri
}

output "artifact_registry_repository_url" {
  description = "Artifact Registry Docker repository URL for pushing Cloud Ops Agent images."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.agent_repo.repository_id}"
}

output "secret_manager_secret_ids" {
  description = "Map of provisioned Google Cloud Secret Manager secret resource IDs (empty when enable_secret_manager is false)."
  value       = { for k, s in google_secret_manager_secret.agent_secrets : k => s.id }
}

output "recommended_readonly_iam_roles" {
  description = "Complete list of least-privilege read-only IAM roles bound to the Cloud Ops observer Service Account."
  value       = keys(local.readonly_iam_roles)
}
