output "cloudfront_domain_name" {
  description = "Production CloudFront's *.cloudfront.net name, for the preview. and apex records (D6 PRs 3 and 4)."
  value       = module.site.domain_name
}

output "cloudfront_distribution_id" {
  description = "Production CloudFront distribution id."
  value       = module.site.distribution_id
}

output "site_bucket" {
  description = "Production site bucket: D1's site_buckets.production and D7's SITE_BUCKET_PRODUCTION."
  value       = module.site.site_bucket
}

output "data_bucket" {
  description = "Production data bucket, for the VM's publishing settings."
  value       = module.site.data_bucket
}

output "publisher_user_name" {
  description = "IAM user whose access key the maintainer creates by hand for the VM."
  value       = module.publisher.user_name
}
