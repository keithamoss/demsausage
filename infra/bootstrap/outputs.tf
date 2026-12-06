output "oidc_provider_arn" {
  description = "GitHub Actions OIDC provider."
  value       = aws_iam_openid_connect_provider.github.arn
}

output "plan_role_arn" {
  description = "Read-only role for PR plans (PRs, and the staging and production branches)."
  value       = aws_iam_role.plan.arn
}

output "apply_staging_role_arn" {
  description = "Apply role for jobs in the terraform-staging environment."
  value       = aws_iam_role.apply_staging.arn
}

output "apply_production_role_arn" {
  description = "Apply role for jobs in the terraform-production environment."
  value       = aws_iam_role.apply_production.arn
}

output "log_bucket_prefix" {
  description = "Name prefix every log bucket must use, so the plan role can't read it."
  value       = local.log_bucket_prefix
}

output "site_deploy_role_arns" {
  description = "Site-deploy role per environment, for D7 (repository variables SITE_DEPLOY_ROLE_ARN_STAGING and SITE_DEPLOY_ROLE_ARN_PRODUCTION)."
  value       = { for env, role in aws_iam_role.site_deploy : env => role.arn }
}
