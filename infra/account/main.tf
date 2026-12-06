data "aws_caller_identity" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id

  # Every log bucket starts with demsausage-logs-, so the plan role's
  # s3:GetObject deny covers it (infra/bootstrap, round 158). The account id
  # keeps the names globally unique without committing it.
  cloudtrail_bucket = "demsausage-logs-cloudtrail-${local.account_id}"
  logpush_bucket    = "demsausage-logs-logpush-${local.account_id}"

  # Spelled out rather than read from the trail: the bucket policy, which names
  # the trail, has to exist before the trail does.
  trail_name = "demsausage-management-events"
  trail_arn  = "arn:aws:cloudtrail:ap-southeast-2:${local.account_id}:trail/${local.trail_name}"

  # Cloudflare's own IAM user that writes Logpush files to S3. It's named in
  # Cloudflare's Logpush S3 docs ("Enable Amazon S3", checked 2026-12-05).
  cloudflare_logpush_principal = "arn:aws:iam::391854517948:user/cloudflare-logpush"
}

# --- Account-wide guard rails ---

# The Logpush bucket policy below grants one named Cloudflare principal, which
# S3 doesn't count as public, so this doesn't block it.
resource "aws_s3_account_public_access_block" "this" {
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# No EC2 is planned; this is cheap insurance (doc 19 §7).
resource "aws_ebs_encryption_by_default" "this" {
  enabled = true
}

# Zone of trust: this account. Expected findings: the Logpush bucket's grant
# to Cloudflare (intended, round 158).
resource "aws_accessanalyzer_analyzer" "account" {
  analyzer_name = "demsausage-account"
  type          = "ACCOUNT"
}

# --- CloudTrail: management events, every region ---

resource "aws_s3_bucket" "cloudtrail" {
  bucket = local.cloudtrail_bucket

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "cloudtrail" {
  bucket                  = aws_s3_bucket.cloudtrail.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "cloudtrail" {
  bucket = aws_s3_bucket.cloudtrail.id

  versioning_configuration {
    status = "Enabled"
  }
}

# The policy CloudTrail needs to write, limited to this trail, and the lock:
# nobody may delete the logs or the bucket (doc 19 §7 "locked").
data "aws_iam_policy_document" "cloudtrail_bucket" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.cloudtrail.arn, "${aws_s3_bucket.cloudtrail.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }

  statement {
    sid       = "DenyDeletes"
    effect    = "Deny"
    actions   = ["s3:DeleteObject*", "s3:DeleteBucket"]
    resources = [aws_s3_bucket.cloudtrail.arn, "${aws_s3_bucket.cloudtrail.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }
  }

  statement {
    sid       = "CloudTrailAclCheck"
    actions   = ["s3:GetBucketAcl"]
    resources = [aws_s3_bucket.cloudtrail.arn]

    principals {
      type        = "Service"
      identifiers = ["cloudtrail.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceArn"
      values   = [local.trail_arn]
    }
  }

  statement {
    sid       = "CloudTrailWrite"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.cloudtrail.arn}/AWSLogs/${local.account_id}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudtrail.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceArn"
      values   = [local.trail_arn]
    }
  }
}

resource "aws_s3_bucket_policy" "cloudtrail" {
  bucket = aws_s3_bucket.cloudtrail.id
  policy = data.aws_iam_policy_document.cloudtrail_bucket.json

  # S3 rejects a bucket policy while the bucket's public access block is
  # still being applied, so wait for it.
  depends_on = [aws_s3_bucket_public_access_block.cloudtrail]
}

# Management events (read and write) are the default event selector.
resource "aws_cloudtrail" "management" {
  name                          = local.trail_name
  s3_bucket_name                = aws_s3_bucket.cloudtrail.id
  is_multi_region_trail         = true
  include_global_service_events = true
  enable_log_file_validation    = true

  depends_on = [aws_s3_bucket_policy.cloudtrail]
}

# --- The Logpush access-log bucket (round 158), kept forever ---

resource "aws_s3_bucket" "logpush" {
  bucket = local.logpush_bucket

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "logpush" {
  bucket                  = aws_s3_bucket.logpush.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# The files are gzipped already. Glacier Instant Retrieval after 90 days keeps
# them readable without a restore; there's no expiry. S3 skips objects under
# 128 KB by default, so the size filter makes it move every file, as D2 asks.
resource "aws_s3_bucket_lifecycle_configuration" "logpush" {
  bucket = aws_s3_bucket.logpush.id

  rule {
    id     = "glacier-ir-after-90-days"
    status = "Enabled"

    filter {
      object_size_greater_than = 0
    }

    transition {
      days          = 90
      storage_class = "GLACIER_IR"
    }
  }
}

# Cloudflare's Logpush user may only put objects (the ownership challenge file
# and the logs). Access Analyzer flags this cross-account grant; that's intended.
data "aws_iam_policy_document" "logpush_bucket" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.logpush.arn, "${aws_s3_bucket.logpush.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }

  statement {
    sid       = "CloudflareLogpushWrite"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.logpush.arn}/*"]

    principals {
      type        = "AWS"
      identifiers = [local.cloudflare_logpush_principal]
    }
  }
}

resource "aws_s3_bucket_policy" "logpush" {
  bucket = aws_s3_bucket.logpush.id
  policy = data.aws_iam_policy_document.logpush_bucket.json

  depends_on = [aws_s3_bucket_public_access_block.logpush]
}
