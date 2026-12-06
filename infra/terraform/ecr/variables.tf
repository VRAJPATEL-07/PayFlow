variable "force_delete" {
  description = "Allow intentional destruction of ECR repositories that still contain images"
  type        = bool
  default     = false
}
