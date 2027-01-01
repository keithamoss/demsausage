output "logpush_bucket_name" {
  description = "The Logpush access-log bucket, for infra/cloudflare's Logpush job (D6)."
  value       = aws_s3_bucket.logpush.id
}

output "logpush_bucket_arn" {
  description = "ARN of the Logpush access-log bucket."
  value       = aws_s3_bucket.logpush.arn
}
