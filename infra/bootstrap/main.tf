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

    # The apply and deploy jobs run under GitHub environments (D3, D7), so their
    # OIDC subject is the environment, not the branch. Each environment allows
    # only its branch, and the production ones need the maintainer's approval,
    # so they must exist before this is applied (README). No branch subjects:
    # they would let a job skip the production reviewer.
    apply-staging = {
      test     = "StringEquals"
      subjects = ["repo:${local.repo}:environment:terraform-staging"]
    }

    apply-production = {
      test     = "StringEquals"
      subjects = ["repo:${local.repo}:environment:terraform-production"]
    }

    site-deploy-staging = {
      test     = "StringEquals"
      subjects = ["repo:${local.repo}:environment:site-staging"]
    }

    site-deploy-production = {
      test     = "StringEquals"
      subjects = ["repo:${local.repo}:environment:site-production"]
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

  # The origin header value is in infra/cloudflare's state, in both env
  # roots' states (D5 reads it into the CloudFront Function), and in the
  # function's code. Those roots are planned under their environments (D3).
  statement {
    sid     = "DenyOriginHeaderState"
    effect  = "Deny"
    actions = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = [
      "arn:aws:s3:::${var.state_bucket}/cloudflare/terraform.tfstate",
      "arn:aws:s3:::${var.state_bucket}/envs/staging/terraform.tfstate",
      "arn:aws:s3:::${var.state_bucket}/envs/production/terraform.tfstate",
    ]
  }

  statement {
    sid       = "DenyFunctionCode"
    effect    = "Deny"
    actions   = ["cloudfront:GetFunction"]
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

# Staging and production share one account, so apply-staging (admin) is kept
# off production: its buckets and distributions, its publisher user, the
# production roles, the production state, and this role's own policies, so
# it can't lift the deny. A separate production account is the long-term fix.
data "aws_iam_policy_document" "production_guard" {
  statement {
    sid     = "DenyProductionBuckets"
    effect  = "Deny"
    actions = ["s3:*"]
    resources = [
      "arn:aws:s3:::*-production",
      "arn:aws:s3:::*-production/*",
      "arn:aws:s3:::${var.site_buckets["production"]}",
      "arn:aws:s3:::${var.site_buckets["production"]}/*",
    ]
  }

  statement {
    sid       = "DenyProductionState"
    effect    = "Deny"
    actions   = ["s3:PutObject", "s3:DeleteObject", "s3:DeleteObjectVersion"]
    resources = ["arn:aws:s3:::${var.state_bucket}/envs/production/*"]
  }

  statement {
    sid       = "DenyProductionDistributions"
    effect    = "Deny"
    actions   = ["cloudfront:*"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/env"
      values   = ["production"]
    }
  }

  statement {
    sid       = "DenyCreatingProductionDistributions"
    effect    = "Deny"
    actions   = ["cloudfront:CreateDistribution*", "cloudfront:TagResource"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/env"
      values   = ["production"]
    }
  }

  # No way round the guard through a new identity: the staging roots use
  # hand-made access keys and create one role, the load test clone's EC2 role
  # (D11), so apply-staging can't give a user a key or a password, assume a
  # role, or create, retrust or pass any other role. The clone's role may only
  # be passed to EC2 and only gets the Session Manager policy. Part C's Lambda
  # roles will need a permissions boundary instead.
  statement {
    sid    = "DenyNewIdentityPaths"
    effect = "Deny"
    actions = [
      "iam:CreateAccessKey",
      "iam:CreateLoginProfile",
      "sts:AssumeRole",
    ]
    resources = ["*"]
  }

  statement {
    sid    = "DenyNewRoles"
    effect = "Deny"
    actions = [
      "iam:CreateRole",
      "iam:UpdateAssumeRolePolicy",
      "iam:PassRole",
    ]
    not_resources = ["arn:aws:iam::*:role/loadtest-clone"]
  }

  statement {
    sid       = "LimitLoadTestCloneRole"
    effect    = "Deny"
    actions   = ["iam:PassRole"]
    resources = ["arn:aws:iam::*:role/loadtest-clone"]
    condition {
      test     = "StringNotEquals"
      variable = "iam:PassedToService"
      values   = ["ec2.amazonaws.com"]
    }
  }

  statement {
    sid       = "LimitLoadTestClonePolicies"
    effect    = "Deny"
    actions   = ["iam:PutRolePolicy"]
    resources = ["arn:aws:iam::*:role/loadtest-clone"]
  }

  statement {
    sid       = "LimitLoadTestCloneAttachments"
    effect    = "Deny"
    actions   = ["iam:AttachRolePolicy"]
    resources = ["arn:aws:iam::*:role/loadtest-clone"]
    condition {
      test     = "ArnNotEquals"
      variable = "iam:PolicyARN"
      values   = ["arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"]
    }
  }

  statement {
    sid     = "DenyProductionIdentitiesAndOwnRole"
    effect  = "Deny"
    actions = ["iam:*"]
    resources = [
      "arn:aws:iam::*:user/demsausage-publisher-production",
      "arn:aws:iam::*:role/apply-production",
      "arn:aws:iam::*:role/site-deploy-production",
      "arn:aws:iam::*:role/apply-staging",
    ]
  }
}

resource "aws_iam_role_policy" "apply_staging_production_guard" {
  name   = "production-guard"
  role   = aws_iam_role.apply_staging.id
  policy = data.aws_iam_policy_document.production_guard.json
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
