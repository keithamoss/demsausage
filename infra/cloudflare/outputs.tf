output "staging_certificate_arn" {
  description = "Issued ACM certificate for staging.democracysausage.org, for infra/envs/staging (D4 PR 2)."
  value       = aws_acm_certificate_validation.staging.certificate_arn
}

output "production_certificate_arn" {
  description = "Issued ACM certificate for democracysausage.org and preview.democracysausage.org, for infra/envs/production (D8)."
  value       = aws_acm_certificate_validation.production.certificate_arn
}

output "origin_header_name" {
  description = "Name of the secret header Cloudflare sends to CloudFront, for the CloudFront Function (D5)."
  value       = local.origin_header_name
}

output "origin_header_value" {
  description = "Value of the secret origin header, for the CloudFront Function (D5)."
  value       = random_password.origin_header.result
  sensitive   = true
}
