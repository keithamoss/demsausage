output "site_bucket" {
  description = "Site bucket name: the app build, deployed by D7."
  value       = aws_s3_bucket.site.bucket
}

output "data_bucket" {
  description = "Data bucket name: data/... and api/0.1/..., written by the VM's publishing job."
  value       = aws_s3_bucket.data.bucket
}

output "data_bucket_arn" {
  description = "Data bucket ARN, for the VM publisher user."
  value       = aws_s3_bucket.data.arn
}

output "distribution_id" {
  description = "CloudFront distribution id."
  value       = aws_cloudfront_distribution.this.id
}

output "domain_name" {
  description = "CloudFront's *.cloudfront.net name, which Cloudflare's record points at (D6)."
  value       = aws_cloudfront_distribution.this.domain_name
}
