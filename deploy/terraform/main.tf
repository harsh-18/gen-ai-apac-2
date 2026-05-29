# Terraform Core Infrastructure Configuration
# Target Regions: Primary (asia-south1), DR (asia-southeast1)

terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.15.0"
    }
  }
}

provider "google" {
  project = var.project_id
}

# --- VPC & Subnets ---
resource "google_compute_network" "vpc_network" {
  name                    = "${var.project_name}-vpc"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "subnet_primary" {
  name          = "${var.project_name}-subnet-${var.primary_region}"
  ip_cidr_range = "10.0.1.0/24"
  region        = var.primary_region
  network       = google_compute_network.vpc_network.id
}

resource "google_compute_subnetwork" "subnet_dr" {
  name          = "${var.project_name}-subnet-${var.dr_region}"
  ip_cidr_range = "10.0.2.0/24"
  region        = var.dr_region
  network       = google_compute_network.vpc_network.id
}

# --- Serverless VPC Access Connectors ---
resource "google_vpc_access_connector" "vpc_connector_primary" {
  name          = "vpc-conn-${var.primary_region}"
  region        = var.primary_region
  ip_cidr_range = "10.8.1.0/28"
  network       = google_compute_network.vpc_network.name
}

resource "google_vpc_access_connector" "vpc_connector_dr" {
  name          = "vpc-conn-${var.dr_region}"
  region        = var.dr_region
  ip_cidr_range = "10.8.2.0/28"
  network       = google_compute_network.vpc_network.name
}

# --- Cloud Memorystore (Redis Caching Tiers) ---
resource "google_redis_instance" "redis_primary" {
  name               = "redis-${var.project_name}-${var.primary_region}"
  tier               = "BASIC"
  memory_size_gb     = 1
  region             = var.primary_region
  authorized_network = google_compute_network.vpc_network.id
  connect_mode       = "PRIVATE_SERVICE_ACCESS"

  redis_version = "REDIS_7_0"
  display_name  = "Primary Cache Tier"
}

resource "google_redis_instance" "redis_dr" {
  name               = "redis-${var.project_name}-${var.dr_region}"
  tier               = "BASIC"
  memory_size_gb     = 1
  region             = var.dr_region
  authorized_network = google_compute_network.vpc_network.id
  connect_mode       = "PRIVATE_SERVICE_ACCESS"

  redis_version = "REDIS_7_0"
  display_name  = "DR Cache Tier"
}

# --- Firestore (Memory Sessions Store) ---
resource "google_firestore_database" "firestore_db" {
  name        = "(default)"
  location_id = var.firestore_location
  type        = "FIRESTORE_NATIVE"
}

# --- Secret Manager (Secure Keys Boundary) ---
resource "google_secret_manager_secret" "api_gateway_key" {
  secret_id = "api-gateway-key"
  replication {
    auto {}
  }
}

# --- IAM Custom Service Account ---
resource "google_service_account" "genai_sa" {
  account_id   = "genai-runtime-sa"
  display_name = "Service Account for Cloud Run GenAI API execution"
}

# Grant Vertex AI access
resource "google_project_iam_member" "vertex_ai_user" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.genai_sa.email}"
}

# Grant Firestore access
resource "google_project_iam_member" "firestore_user" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.genai_sa.email}"
}

# Grant Secret Manager Access
resource "google_secret_manager_secret_iam_member" "secret_accessor" {
  secret_id = google_secret_manager_secret.api_gateway_key.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.genai_sa.email}"
}

# --- Cloud Run (API Server Instances) ---
resource "google_cloud_run_v2_service" "api_primary" {
  name     = "${var.project_name}-api-${var.primary_region}"
  location = var.primary_region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.genai_sa.email
    
    vpc_access {
      connector = google_vpc_access_connector.vpc_connector_primary.id
      egress    = "PRIVATE_RANGES_ONLY"
    }

    containers {
      image = "asia-docker.pkg.dev/${var.project_id}/${var.project_name}-registry/genai-api:latest"
      
      resources {
        limits = {
          cpu    = "2"
          memory = "4Gi"
        }
      }

      ports {
        container_port = 8080
      }

      env {
        name  = "ENV"
        value = "production"
      }
      env {
        name  = "USE_MOCK_SERVICES"
        value = "false"
      }
      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "GCP_PRIMARY_REGION"
        value = var.primary_region
      }
      env {
        name  = "REDIS_HOST"
        value = google_redis_instance.redis_primary.host
      }
      env {
        name  = "REDIS_PORT"
        value = tostring(google_redis_instance.redis_primary.port)
      }
    }

    scaling {
      min_instance_count = 1   # Warm instance prevents cold start latencies
      max_instance_count = 100 # Smooth horizontal autoscaling
    }
  }
}

resource "google_cloud_run_v2_service" "api_dr" {
  name     = "${var.project_name}-api-${var.dr_region}"
  location = var.dr_region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.genai_sa.email
    
    vpc_access {
      connector = google_vpc_access_connector.vpc_connector_dr.id
      egress    = "PRIVATE_RANGES_ONLY"
    }

    containers {
      image = "asia-docker.pkg.dev/${var.project_id}/${var.project_name}-registry/genai-api:latest"
      
      resources {
        limits = {
          cpu    = "2"
          memory = "4Gi"
        }
      }

      ports {
        container_port = 8080
      }

      env {
        name  = "ENV"
        value = "production"
      }
      env {
        name  = "USE_MOCK_SERVICES"
        value = "false"
      }
      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "GCP_PRIMARY_REGION"
        value = var.dr_region
      }
      env {
        name  = "REDIS_HOST"
        value = google_redis_instance.redis_dr.host
      }
      env {
        name  = "REDIS_PORT"
        value = tostring(google_redis_instance.redis_dr.port)
      }
    }

    scaling {
      min_instance_count = 0   # DR instance scales down when idle to control costs
      max_instance_count = 100
    }
  }
}

# --- Cloud Armor Security Policies ---
resource "google_compute_security_policy" "cloud_armor_policy" {
  name        = "${var.project_name}-waf-shield"
  description = "Cloud Armor protection to shield endpoints against DDoS and OWASP Top 10"

  rule {
    action   = "deny(403)"
    priority = "1000"
    match {
      expr {
        expression = "evaluatePreconfiguredExpr('sqli-v33-stable')"
      }
    }
    description = "OWASP SQL Injection defense shielding"
  }

  rule {
    action   = "allow"
    priority = "2147483647"
    match {
      versioned_expr = "SRC_IPS_V1"
      config {
        src_ip_ranges = ["*"]
      }
    }
    description = "Allow general traffic"
  }
}
