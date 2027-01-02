output "arn" {
  description = "The function's ARN, for static_site's function_arn."
  value       = aws_cloudfront_function.this.arn
}
