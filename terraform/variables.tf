variable "project_id" {
  description = "GCP project ID where the Cloud Ops Agent runtime, Artifact Registry, and Secret Manager resources are deployed."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id must be a valid GCP project ID (6-30 lowercase letters, digits, or hyphens)."
  }
}

variable "organization_id" {
  description = "Numeric GCP Organization ID inspected by the read-only Cloud Ops Service Account (e.g., 123456789012)."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{6,20}$", var.organization_id))
    error_message = "organization_id must be a numeric GCP organization ID."
  }
}

variable "region" {
  description = "Primary GCP region for Cloud Run v2 and Artifact Registry resources."
  type        = string
  default     = "us-central1"
}

variable "service_account_id" {
  description = "Account ID for the dedicated read-only GCP inspection Service Account (no static JSON keys are ever created)."
  type        = string
  default     = "cloud-ops-readonly-sa"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.service_account_id))
    error_message = "service_account_id must be 6-30 characters of lowercase letters, digits, or hyphens."
  }
}

variable "runtime_service_account_id" {
  description = "Account ID for the dedicated Cloud Run v2 runtime Service Account (separated from the org read-only observer SA)."
  type        = string
  default     = "cloud-ops-runtime-sa"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.runtime_service_account_id))
    error_message = "runtime_service_account_id must be 6-30 characters of lowercase letters, digits, or hyphens."
  }
}

variable "agent_image" {
  description = "Full container image URI for the Cloud Ops ADK Agent (e.g., us-central1-docker.pkg.dev/acme-prod-core/cloud-ops-agent/cloud-ops-agent:v1.0.0)."
  type        = string
  default     = "us-central1-docker.pkg.dev/acme-prod-core/cloud-ops-agent/cloud-ops-agent:latest"
}

variable "enable_secret_manager" {
  description = "When true, provision Google Cloud Secret Manager secret metadata and bind least-privilege secretAccessor ONLY to the runtime Service Account."
  type        = bool
  default     = true
}

variable "enable_integration_token_env" {
  description = "When true (and enable_secret_manager is true), mount the optional integration token secret into Cloud Run as CLOUD_OPS_INTEGRATION_TOKEN. Keep false until a secret version is added."
  type        = bool
  default     = false
}

variable "enable_org_iam_bindings" {
  description = "When true, attach the read-only IAM roles at the GCP Organization scope in addition to project scope. Set to false for project-only pilots."
  type        = bool
  default     = true
}

variable "service_name" {
  description = "Name of the Cloud Run v2 service hosting the Cloud Ops ADK Agent."
  type        = string
  default     = "cloud-ops-agent"
}

variable "artifact_registry_repository_id" {
  description = "Artifact Registry Docker repository ID storing Cloud Ops Agent container images."
  type        = string
  default     = "cloud-ops-agent"
}

variable "cloud_ops_mode" {
  description = "Runtime operating mode for the Cloud Ops Agent ('live' for real GCP APIs, 'mock' for synthetic dataset demonstrations)."
  type        = string
  default     = "live"

  validation {
    condition     = contains(["mock", "live"], var.cloud_ops_mode)
    error_message = "cloud_ops_mode must be either 'mock' or 'live'."
  }
}

variable "fast_model" {
  description = "Default low-latency Gemini 4 model used for routing, triage, scanning, and high-frequency read queries."
  type        = string
  default     = "gemini-4-hydrogen"
}

variable "pro_model" {
  description = "Default reasoning Gemini 4 model used for orchestration, synthesis, optimization analysis, and executive reporting."
  type        = string
  default     = "gemini-4-neon"
}

variable "min_instance_count" {
  description = "Minimum number of warm Cloud Run v2 instances."
  type        = number
  default     = 0
}

variable "max_instance_count" {
  description = "Maximum number of Cloud Run v2 instances for autoscaling."
  type        = number
  default     = 5
}

variable "otel_exporter_otlp_endpoint" {
  description = "Optional OpenTelemetry OTLP collector endpoint URL. Leave empty to export telemetry solely to Cloud Logging/Cloud Trace."
  type        = string
  default     = ""
}

variable "labels" {
  description = "Common GCP resource labels applied across Cloud Run, Artifact Registry, and Secret Manager resources."
  type        = map(string)
  default = {
    application   = "cloud-ops-agent"
    managed_by    = "terraform"
    security_tier = "read-only"
  }
}
