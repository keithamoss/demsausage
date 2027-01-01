variable "env" {
  description = "Environment name, used in the function's name: staging or production."
  type        = string
}

variable "origin_header_name" {
  description = "Name of the secret header Cloudflare adds, from infra/cloudflare's origin_header_name output."
  type        = string
}

variable "origin_header_value" {
  description = "Value of the secret header, from infra/cloudflare's origin_header_value output."
  type        = string
  sensitive   = true
}
