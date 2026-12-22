# =============================================================================
# Core Infrastructure: APIs, Artifact Registry, Cloud Run v2, and Observability
# =============================================================================

locals {
  required_google_apis = toset([
    "artifactregistry.googleapis.com",
    "cloudasset.googleapis.com",
    "cloudtrace.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "recommender.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "servicehealth.googleapis.com",
  ])
}

resource "google_project_service" "required_apis" {
  for_each = local.required_google_apis

  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

# Artifact Registry Docker repository for Cloud Ops Agent container images
resource "google_artifact_registry_repository" "agent_repo" {
  project       = var.project_id
  location      = var.region
  repository_id = var.artifact_registry_repository_id
  description   = "Container image repository for the Cloud Ops ADK Agent."
  format        = "DOCKER"
  labels        = var.labels

  cleanup_policies {
    id     = "keep-recent-versions"
    action = "KEEP"

    most_recent_versions {
      keep_count = 10
    }
  }

  depends_on = [google_project_service.required_apis]
}

# Cloud Run v2 service deploying the Cloud Ops ADK Agent container
# NOTE: No `allUsers` IAM invoker binding is created — callers must authenticate
# with IAM (or front this service with IAP / Internal Load Balancer).
resource "google_cloud_run_v2_service" "cloud_ops_agent" {
  name     = var.service_name
  project  = var.project_id
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"
  labels   = var.labels

  template {
    service_account = google_service_account.runtime.email
    labels          = var.labels

    scaling {
      min_instance_count = var.min_instance_count
      max_instance_count = var.max_instance_count
    }

    containers {
      image = var.agent_image

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "2"
          memory = "1Gi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }

      env {
        name  = "CLOUD_OPS_MODE"
        value = var.cloud_ops_mode
      }

      env {
        name  = "GCP_ORG_ID"
        value = var.organization_id
      }

      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }

      env {
        name  = "GCP_READONLY_SERVICE_ACCOUNT"
        value = google_service_account.readonly.email
      }

      env {
        name  = "FAST_MODEL"
        value = var.fast_model
      }

      env {
        name  = "PRO_MODEL"
        value = var.pro_model
      }

      env {
        name  = "SECRET_MANAGER_PROJECT_ID"
        value = var.project_id
      }

      # Structured Cloud Logging + OpenTelemetry resource configuration
      env {
        name  = "LOG_FORMAT"
        value = "json"
      }

      env {
        name  = "OTEL_SERVICE_NAME"
        value = var.service_name
      }

      env {
        name  = "OTEL_RESOURCE_ATTRIBUTES"
        value = "service.namespace=cloud-ops,cloud.provider=gcp,cloud.region=${var.region}"
      }

      dynamic "env" {
        for_each = var.otel_exporter_otlp_endpoint != "" ? [var.otel_exporter_otlp_endpoint] : []
        content {
          name  = "OTEL_EXPORTER_OTLP_ENDPOINT"
          value = env.value
        }
      }

      # Inject Gemini API key via Secret Manager reference (never plaintext)
      dynamic "env" {
        for_each = {
          for k, s in google_secret_manager_secret.agent_secrets : k => s
          if k == "gemini_api_key"
        }
        content {
          name = "GOOGLE_API_KEY"
          value_source {
            secret_key_ref {
              secret  = env.value.secret_id
              version = "latest"
            }
          }
        }
      }

      # Inject optional integration token via Secret Manager reference when enabled
      dynamic "env" {
        for_each = {
          for k, s in google_secret_manager_secret.agent_secrets : k => s
          if k == "integration_token" && var.enable_integration_token_env
        }
        content {
          name = "CLOUD_OPS_INTEGRATION_TOKEN"
          value_source {
            secret_key_ref {
              secret  = env.value.secret_id
              version = "latest"
            }
          }
        }
      }

      startup_probe {
        initial_delay_seconds = 10
        timeout_seconds       = 5
        period_seconds        = 10
        failure_threshold     = 6

        tcp_socket {
          port = 8080
        }
      }

      liveness_probe {
        initial_delay_seconds = 20
        timeout_seconds       = 5
        period_seconds        = 30
        failure_threshold     = 3

        http_get {
          path = "/"
          port = 8080
        }
      }
    }
  }

  depends_on = [
    google_project_service.required_apis,
    google_secret_manager_secret_iam_member.runtime_secret_accessor,
    google_project_iam_member.runtime_telemetry_bindings,
  ]
}

# Cloud Logging log-based metric tracking agent runtime errors for SRE alerting
resource "google_logging_metric" "agent_error_count" {
  name        = "${var.service_name}-error-count"
  project     = var.project_id
  description = "Count of ERROR or higher severity structured logs emitted by the Cloud Ops ADK Agent."
  filter      = "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${var.service_name}\" AND severity>=ERROR"

  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }

  depends_on = [google_project_service.required_apis]
}
