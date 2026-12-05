locals {
  repo = "keithamoss/demsausage"

  # Every bucket holding logs with visitor IPs (CloudTrail, Logpush, CloudFront
  # standard logs) is named with this prefix, so the plan role's deny covers
  # buckets that infra/account and the env roots create later (round 158).
  log_bucket_prefix = "demsausage-logs-"

  allowed_regions = ["ap-southeast-2", "us-east-1"]
}

# GitHub's OIDC provider. AWS validates GitHub's certificate itself, so no
# thumbprint is needed.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

# Who can assume each role: the `sub` claims GitHub puts in the job's OIDC token.
locals {
  trust = {
    # PR jobs, plus pushes to staging and production (maintainer, 2026-12-05).
    # Fork PRs get no OIDC token.
    plan = {
      test = "StringEquals"
      subjects = [
        "repo:${local.repo}:pull_request",
        "repo:${local.repo}:ref:refs/heads/staging",
        "repo:${local.repo}:ref:refs/heads/production",
      ]
    }

    # Round 158: the infra/cloudflare job names the cloudflare-apply environment,
    # so its subject is the environment one. That environment's "staging only"
    # branch rule is what keeps other branches out, so it must exist before
    # this is applied (README).
    apply-staging = {
      test = "StringEquals"
      subjects = [
        "repo:${local.repo}:ref:refs/heads/staging",
        "repo:${local.repo}:environment:cloudflare-apply",
      ]
    }

    apply-production = {
      test     = "StringEquals"
      subjects = ["repo:${local.repo}:ref:refs/heads/production"]
    }

    site-deploy-staging = {
      test     = "StringEquals"
      subjects = ["repo:${local.repo}:ref:refs/heads/staging"]
    }

    site-deploy-production = {
      test     = "StringEquals"
      subjects = ["repo:${local.repo}:ref:refs/heads/production"]
    }
  }
}

data "aws_iam_policy_document" "trust" {
  for_each = local.trust

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = each.value.test
      variable = "token.actions.githubusercontent.com:sub"
      values   = each.value.subjects
    }
  }
}

# --- plan: read-only, for PR plans ---

resource "aws_iam_role" "plan" {
  name               = "plan"
  assume_role_policy = data.aws_iam_policy_document.trust["plan"].json
}

resource "aws_iam_role_policy_attachment" "plan_read_only" {
  role       = aws_iam_role.plan.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "plan" {
  statement {
    sid       = "ReadAllState"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::${var.state_bucket}"]
  }

  statement {
    sid       = "ReadAllStateObjects"
    actions   = ["s3:GetObject"]
    resources = ["arn:aws:s3:::${var.state_bucket}/*"]
  }

  # use_lockfile writes and removes <key>.tflock next to each state file.
  statement {
    sid       = "WriteLockFiles"
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["arn:aws:s3:::${var.state_bucket}/*.tflock"]
  }

  # Round 158: PR plans must never read access logs, which hold visitor IPs.
  statement {
    sid       = "DenyLogReads"
    effect    = "Deny"
    actions   = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = ["arn:aws:s3:::${local.log_bucket_prefix}*/*"]
  }

  # CloudTrail's event history returns the same source IPs through the API.
  statement {
    sid       = "DenyCloudTrailEventHistory"
    effect    = "Deny"
    actions   = ["cloudtrail:LookupEvents"]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "plan" {
  name   = "state-and-log-deny"
  role   = aws_iam_role.plan.id
  policy = data.aws_iam_policy_document.plan.json
}

resource "aws_iam_role_policy" "plan_region_lock" {
  name   = "region-lock"
  role   = aws_iam_role.plan.id
  policy = data.aws_iam_policy_document.region_lock.json
}

# --- apply-staging and apply-production: admin in the two allowed regions ---

# Every role CI assumes gets this deny (doc 19 §7). Global services (IAM,
# CloudFront, STS's global endpoint) report us-east-1, so they stay allowed.
data "aws_iam_policy_document" "region_lock" {
  statement {
    sid       = "DenyOtherRegions"
    effect    = "Deny"
    actions   = ["*"]
    resources = ["*"]

    condition {
      test     = "StringNotEquals"
      variable = "aws:RequestedRegion"
      values   = local.allowed_regions
    }
  }
}

resource "aws_iam_role" "apply_staging" {
  name               = "apply-staging"
  assume_role_policy = data.aws_iam_policy_document.trust["apply-staging"].json
  tags               = { env = "staging" }
}

resource "aws_iam_role_policy_attachment" "apply_staging_admin" {
  role       = aws_iam_role.apply_staging.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

resource "aws_iam_role_policy" "apply_staging_region_lock" {
  name   = "region-lock"
  role   = aws_iam_role.apply_staging.id
  policy = data.aws_iam_policy_document.region_lock.json
}

resource "aws_iam_role" "apply_production" {
  name               = "apply-production"
  assume_role_policy = data.aws_iam_policy_document.trust["apply-production"].json
  tags               = { env = "production" }
}

resource "aws_iam_role_policy_attachment" "apply_production_admin" {
  role       = aws_iam_role.apply_production.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

resource "aws_iam_role_policy" "apply_production_region_lock" {
  name   = "region-lock"
  role   = aws_iam_role.apply_production.id
  policy = data.aws_iam_policy_document.region_lock.json
}

# --- site-deploy-staging and site-deploy-production: D7's deploy workflow ---

# Each writes only its own environment's site bucket, never the data bucket.
data "aws_iam_policy_document" "site_deploy" {
  for_each = var.site_buckets

  statement {
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::${each.value}"]
  }

  statement {
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["arn:aws:s3:::${each.value}/*"]
  }
}

resource "aws_iam_role" "site_deploy" {
  for_each = var.site_buckets

  name               = "site-deploy-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.trust["site-deploy-${each.key}"].json
  tags               = { env = each.key }
}

resource "aws_iam_role_policy" "site_deploy" {
  for_each = var.site_buckets

  name   = "site-bucket-write"
  role   = aws_iam_role.site_deploy[each.key].id
  policy = data.aws_iam_policy_document.site_deploy[each.key].json
}

resource "aws_iam_role_policy" "site_deploy_region_lock" {
  for_each = var.site_buckets

  name   = "region-lock"
  role   = aws_iam_role.site_deploy[each.key].id
  policy = data.aws_iam_policy_document.region_lock.json
}
