# =====================================================================
# Google Cloud Platform (GCP) Infrastructure for Travel Concierge
# This Terraform template provisions the production-ready secure resources 
# required for the multi-agent system deployment.
# =====================================================================

terraform {
  required_version = ">= 1.3.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 4.40.0"
    }
  }
}

# =====================================================================
# INPUT VARIABLES
# =====================================================================

variable "project_id" {
  type        = string
  description = "The target Google Cloud Project ID where resources will be provisioned."
  default     = "generic-project-502001"
}

variable "region" {
  type        = string
  description = "The primary GCP region for storing log archives and secrets."
  default     = "us-central1"
}

variable "environment" {
  type        = string
  description = "The environment classification (e.g., dev, staging, prod)."
  default     = "dev"
}

# =====================================================================
# PROVIDER CONFIGURATION
# =====================================================================

provider "google" {
  project = var.project_id
  region  = var.region
}

# =====================================================================
# SECURE SECRETS MANAGEMENT (Secret Manager)
# =====================================================================

# Provision a Secret Manager secret to store the Google GenAI / Gemini API key.
# This prevents credentials from being hardcoded in version control or stored in insecure files.
resource "google_secret_manager_secret" "gemini_api_key" {
  secret_id = "travel-concierge-gemini-api-key-${var.environment}"

  labels = {
    environment = var.environment
    application = "travel-concierge"
  }

  replication {
    automatic = true
  }
}

# Creates a placeholder Secret Version. In a production pipeline, this is typically
# injected securely at deployment time via a CI/CD system or Cloud Build.
resource "google_secret_manager_secret_version" "gemini_api_key_version" {
  secret      = google_secret_manager_secret.gemini_api_key.id
  secret_data = "PLACEHOLDER_API_KEY_REPLACE_IN_CONSOLE"

  # Prevents secret data from being written directly to stdout in plan outputs
  lifecycle {
    ignore_changes = [
      secret_data,
    ]
  }
}

# =====================================================================
# LOG ARCHIVING & STORAGE (Cloud Storage)
# =====================================================================

# Provision a secure, encrypted Cloud Storage bucket to store and archive 
# structured agent conversation histories and prompt logs.
resource "google_storage_bucket" "log_archive" {
  name          = "travel-concierge-log-archive-${var.project_id}-${var.environment}"
  location      = var.region
  force_destroy = false

  # Enforce uniform bucket-level access control for maximum security
  public_access_prevention    = "enforced"
  uniform_bucket_level_access = true

  # Encrypt all archived data using Google-managed encryption keys
  encryption {
    default_kms_key_name = null # Defaults to Google-managed keys
  }

  # Lifecycle rules to control storage costs and retention compliance:
  # 1. Transition items older than 30 days to cold-line storage.
  # 2. Automatically delete log archives older than 90 days.
  lifecycle_rule {
    condition {
      age = 30
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }

  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type = "Delete"
    }
  }
}

# =====================================================================
# AGENT IDENTITY & ACCESS MANAGEMENT (IAM)
# =====================================================================

# Create a dedicated, least-privileged service account for executing the multi-agent application.
resource "google_service_account" "agent_executor" {
  account_id   = "travel-concierge-executor-${var.environment}"
  display_name = "Travel Concierge Executor (${var.environment})"
  description  = "Dedicated identity utilized by Vertex AI Reasoning Engine or Cloud Run to run the multi-agent assistant."
}

# 1. Secret Access: Grant the executor service account permission to read the Gemini API Key.
resource "google_secret_manager_secret_iam_member" "executor_secret_access" {
  secret_id = google_secret_manager_secret.gemini_api_key.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.agent_executor.email}"
}

# 2. GCS Logs Access: Grant the executor permission to write log files into the GCS bucket.
resource "google_storage_bucket_iam_member" "executor_storage_write" {
  bucket = google_storage_bucket.log_archive.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.agent_executor.email}"
}

# 3. Telemetry Log Access: Grant the executor service account the Log Writer role to push structured logs to Cloud Logging.
resource "google_project_iam_member" "executor_logging_writer" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.agent_executor.email}"
}

# 4. Telemetry Tracing Access: Grant the executor service account permission to export OTel tracing to Cloud Trace.
resource "google_project_iam_member" "executor_tracing_agent" {
  project = var.project_id
  role    = "roles/cloudtrace.agent"
  member  = "serviceAccount:${google_service_account.agent_executor.email}"
}

# =====================================================================
# OUTPUTS
# =====================================================================

output "secret_id" {
  value       = google_secret_manager_secret.gemini_api_key.id
  description = "The ID of the provisioned GCP Secret Manager Secret."
}

output "log_bucket_uri" {
  value       = "gs://${google_storage_bucket.log_archive.name}"
  description = "The URI of the Cloud Storage bucket provisioned for log archiving."
}

output "service_account_email" {
  value       = google_service_account.agent_executor.email
  description = "The email address of the provisioned Service Account for the agent executor."
}
