variable "project_id" {
  type        = string
  description = "The target Google Cloud Project ID"
  default     = "apac-eval-project"
}

variable "project_name" {
  type        = string
  description = "Name signature for all infrastructure services"
  default     = "genai-apac"
}

variable "primary_region" {
  type        = string
  description = "Primary regional service cluster location"
  default     = "asia-south1"
}

variable "dr_region" {
  type        = string
  description = "Disaster Recovery regional replica location"
  default     = "asia-southeast1"
}

variable "firestore_location" {
  type        = string
  description = "Multi-region or regional location designation for Cloud Firestore instance"
  default     = "asia-south1"
}
