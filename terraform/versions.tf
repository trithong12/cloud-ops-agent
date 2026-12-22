terraform {
  required_version = ">= 1.6.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 5.30.0, < 7.0.0"
    }
  }

  # Production deployments should enable a remote GCS state backend with
  # object versioning and CMEK encryption. Leave commented out for local
  # validation (`terraform init -backend=false`).
  #
  # backend "gcs" {
  #   bucket = "acme-prod-core-tfstate"
  #   prefix = "cloud-ops-agent/state"
  # }
}

provider "google" {
  project = var.project_id
  region  = var.region
}
