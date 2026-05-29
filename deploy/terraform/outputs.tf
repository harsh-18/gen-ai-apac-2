output "primary_api_url" {
  value       = google_cloud_run_v2_service.api_primary.uri
  description = "The dynamic endpoint URL of our primary Cloud Run service in Mumbai"
}

output "dr_api_url" {
  value       = google_cloud_run_v2_service.api_dr.uri
  description = "The backup endpoint URL of our recovery Cloud Run service in Singapore"
}

output "redis_primary_host" {
  value       = google_redis_instance.redis_primary.host
  description = "Connection host identifier of primary Memorystore Redis cluster"
}

output "redis_dr_host" {
  value       = google_redis_instance.redis_dr.host
  description = "Connection host identifier of backup Memorystore Redis cluster"
}
