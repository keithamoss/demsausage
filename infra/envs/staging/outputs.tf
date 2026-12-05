output "cloudfront_domain_name" {
  description = "Staging CloudFront's *.cloudfront.net name, for the staging. record (D6 PR 2)."
  value       = module.site.domain_name
}

output "cloudfront_distribution_id" {
  description = "Staging CloudFront distribution id."
  value       = module.site.distribution_id
}

output "site_bucket" {
  description = "Staging site bucket: D1's site_buckets.staging and D7's SITE_BUCKET_STAGING."
  value       = module.site.site_bucket
}

output "data_bucket" {
  description = "Staging data bucket, for the Pi's publishing settings."
  value       = module.site.data_bucket
}

output "log_bucket" {
  description = "Staging CloudFront standard log bucket (30 days)."
  value       = module.site.log_bucket
}

output "publisher_user_name" {
  description = "IAM user whose access key the maintainer creates by hand for the Pi."
  value       = module.publisher.user_name
}
