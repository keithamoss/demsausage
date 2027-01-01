variable "state_bucket" {
  description = "The Terraform state bucket, for reading infra/cloudflare's outputs. CI sets TF_VAR_state_bucket."
  type        = string
}
