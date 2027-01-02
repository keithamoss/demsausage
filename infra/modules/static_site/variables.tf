variable "env" {
  description = "Environment name, used in bucket names and tags: staging or production."
  type        = string

  validation {
    condition     = contains(["staging", "production"], var.env)
    error_message = "env must be staging or production."
  }
}

variable "aliases" {
  description = "Hostnames CloudFront answers to, such as staging.democracysausage.org. Empty until the certificate exists (D4 PR 2, D8)."
  type        = list(string)
  default     = []
}

variable "certificate_arn" {
  description = "ACM certificate in us-east-1 covering the aliases, from infra/cloudflare. Null serves the default *.cloudfront.net certificate."
  type        = string
  default     = null

  validation {
    condition     = length(var.aliases) == 0 || var.certificate_arn != null
    error_message = "aliases need a certificate_arn."
  }
}

variable "backend_domain" {
  description = "The public hostname of Django on the VM (or the Pi), which answers the polling place search and opt-out links, such as backend.democracysausage.org."
  type        = string
}

variable "function_arn" {
  description = "The CloudFront Function run on viewer request on every behaviour (D5). Null attaches no function."
  type        = string
  default     = null
}
