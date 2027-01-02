# One environment's read stack (doc 15 §4.1, §7.1; doc 20 D4): a site bucket
# for the app build, a data bucket for published files, and CloudFront in front
# of both. Cloudflare sits in front of CloudFront and is the real cache.

locals {
  site_bucket = "demsausage-site-${var.env}"
  data_bucket = "demsausage-data-${var.env}"

  # The demsausage-logs- prefix keeps the bucket out of the plan role's reach:
  # CloudFront logs hold visitor IPs in X-Forwarded-For (D1, round 158).
  log_bucket = "demsausage-logs-cloudfront-${var.env}"

  # Both content buckets get the same settings and the same OAC bucket policy.
  content_buckets = {
    site = aws_s3_bucket.site
    data = aws_s3_bucket.data
  }

  # Every behaviour gets the function (D5) on viewer request, once it exists.
  function_associations = var.function_arn == null ? [] : [var.function_arn]
}

# --- Buckets ---

resource "aws_s3_bucket" "site" {
  bucket = local.site_bucket
}

# No versioning: everything in it can be republished from Postgres (rounds 53,
# 82). prevent_destroy stops a bad plan deleting it (round 150).
resource "aws_s3_bucket" "data" {
  bucket = local.data_bucket

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_ownership_controls" "content" {
  for_each = local.content_buckets

  bucket = each.value.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "content" {
  for_each = local.content_buckets

  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "content" {
  for_each = local.content_buckets

  bucket = each.value.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# CloudFront reads both buckets through OAC. ListBucket makes a missing key a
# real 404 rather than a 403 (round 145); everything in them is public anyway.
data "aws_iam_policy_document" "content" {
  for_each = local.content_buckets

  statement {
    sid       = "CloudFrontRead"
    actions   = ["s3:GetObject"]
    resources = ["${each.value.arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.this.arn]
    }
  }

  statement {
    sid       = "CloudFrontList"
    actions   = ["s3:ListBucket"]
    resources = [each.value.arn]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.this.arn]
    }
  }

  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [each.value.arn, "${each.value.arn}/*"]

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
}

resource "aws_s3_bucket_policy" "content" {
  for_each = local.content_buckets

  bucket = each.value.id
  policy = data.aws_iam_policy_document.content[each.key].json

  depends_on = [aws_s3_bucket_public_access_block.content]
}

# --- CloudFront standard logs (round 145): an origin-debugging aid, 30 days ---

resource "aws_s3_bucket" "logs" {
  bucket = local.log_bucket
}

# Standard logs are delivered by writing an ACL grant, so this bucket alone
# keeps ACLs enabled. CloudFront adds its log-delivery grant when the
# distribution's logging is set up.
resource "aws_s3_bucket_ownership_controls" "logs" {
  bucket = aws_s3_bucket.logs.id
  rule {
    object_ownership = "BucketOwnerPreferred"
  }
}

resource "aws_s3_bucket_public_access_block" "logs" {
  bucket                  = aws_s3_bucket.logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Only the TLS deny: CloudFront delivers the logs through its ACL grant.
data "aws_iam_policy_document" "logs" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.logs.arn, "${aws_s3_bucket.logs.arn}/*"]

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
}

resource "aws_s3_bucket_policy" "logs" {
  bucket = aws_s3_bucket.logs.id
  policy = data.aws_iam_policy_document.logs.json

  depends_on = [aws_s3_bucket_public_access_block.logs]
}

# Standard logs support SSE-S3, not KMS.
resource "aws_s3_bucket_server_side_encryption_configuration" "logs" {
  bucket = aws_s3_bucket.logs.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "logs" {
  bucket = aws_s3_bucket.logs.id

  rule {
    id     = "expire-after-30-days"
    status = "Enabled"
    filter {}

    expiration {
      days = 30
    }
  }
}

# --- CloudFront ---

resource "aws_cloudfront_origin_access_control" "this" {
  name                              = "demsausage-${var.env}"
  description                       = "CloudFront to the ${var.env} site and data buckets"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

# Honours the origin's Cache-Control (round 144). With no header, nothing is
# cached (default TTL 0), matching Cloudflare's "bypass if not present". Query
# strings stay out of the key: the function rewrites map image query strings into
# paths before the cache is checked (D5).
resource "aws_cloudfront_cache_policy" "origin_headers" {
  name        = "demsausage-${var.env}-origin-cache-control"
  comment     = "Follow the origin's Cache-Control; no query strings, headers or cookies in the key"
  min_ttl     = 0
  default_ttl = 0
  max_ttl     = 31536000

  parameters_in_cache_key_and_forwarded_to_origin {
    # Lets CloudFront compress the uncompressed files (elections.json, app
    # assets) on the way to Cloudflare. Brotli files stored with
    # Content-Encoding: br are passed through as they are.
    enable_accept_encoding_brotli = true
    enable_accept_encoding_gzip   = true

    cookies_config {
      cookie_behavior = "none"
    }
    headers_config {
      header_behavior = "none"
    }
    query_strings_config {
      query_string_behavior = "none"
    }
  }
}

# For the addresses Django answers (below). Django sends no
# Cache-Control, so nothing is cached. The query string is in the key (which
# also forwards it), so an error that CloudFront holds for a few seconds can't
# be served for a different request. CloudFront only allows that when max_ttl is
# above 0, hence the 1 second.
#
# None of the caller's headers are added: the request goes back through
# Cloudflare to reach the VM, and Cloudflare refuses (error 1000) one that
# already carries its CF-Connecting-IP header. It also keeps the secret origin
# header here. CloudFront forwards X-Forwarded-For whatever this says, so the
# function drops it (infra/cloudfront-function).
resource "aws_cloudfront_cache_policy" "backend" {
  name        = "demsausage-${var.env}-backend"
  comment     = "What Django answers: every query string, no headers or cookies, not cached"
  min_ttl     = 0
  default_ttl = 0
  max_ttl     = 1

  parameters_in_cache_key_and_forwarded_to_origin {
    enable_accept_encoding_brotli = true
    enable_accept_encoding_gzip   = true

    cookies_config {
      cookie_behavior = "none"
    }
    headers_config {
      header_behavior = "none"
    }
    query_strings_config {
      query_string_behavior = "all"
    }
  }
}

data "aws_cloudfront_cache_policy" "caching_disabled" {
  name = "Managed-CachingDisabled"
}

resource "aws_cloudfront_distribution" "this" {
  enabled         = true
  comment         = "demsausage ${var.env}"
  price_class     = "PriceClass_All" # The only class with Australian edges (round 143).
  http_version    = "http2and3"
  is_ipv6_enabled = true
  aliases         = var.aliases

  # A request for "/" would otherwise list the site bucket, since CloudFront may
  # ListBucket. The function rewrites "/" to /index.html too, once it exists.
  default_root_object = "index.html"

  origin {
    origin_id                = "site"
    domain_name              = aws_s3_bucket.site.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.this.id
  }

  # No origin path: the data bucket's keys start with data/ and api/0.1/, the
  # same as the URLs (round 158).
  origin {
    origin_id                = "data"
    domain_name              = aws_s3_bucket.data.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.this.id
  }

  # Django, through Cloudflare (A23's nginx block). Only search/ and the opt-out links use it.
  origin {
    origin_id   = "backend"
    domain_name = var.backend_domain

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  default_cache_behavior {
    target_origin_id       = "site"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true
    cache_policy_id        = aws_cloudfront_cache_policy.origin_headers.id

    dynamic "function_association" {
      for_each = local.function_associations
      content {
        event_type   = "viewer-request"
        function_arn = function_association.value
      }
    }
  }

  # Round 161: CloudFront doesn't cache the manifest, so only Cloudflare's delay
  # applies. Listed first: the first matching behaviour wins.
  ordered_cache_behavior {
    path_pattern           = "/data/elections.json"
    target_origin_id       = "data"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true
    cache_policy_id        = data.aws_cloudfront_cache_policy.caching_disabled.id

    dynamic "function_association" {
      for_each = local.function_associations
      content {
        event_type   = "viewer-request"
        function_arn = function_association.value
      }
    }
  }

  # The public site's only two addresses that Django answers: the polling place
  # search external API users call (doc 24 §9 Q14), and the opt-out links in
  # emails. Before /api/0.1/*, which would match them.
  dynamic "ordered_cache_behavior" {
    for_each = ["/api/0.1/polling_places/search/", "/api/0.1/mail/opt_out/"]
    content {
      path_pattern           = ordered_cache_behavior.value
      target_origin_id       = "backend"
      viewer_protocol_policy = "redirect-to-https"
      allowed_methods        = ["GET", "HEAD"]
      cached_methods         = ["GET", "HEAD"]
      compress               = true
      cache_policy_id        = aws_cloudfront_cache_policy.backend.id

      dynamic "function_association" {
        for_each = local.function_associations
        content {
          event_type   = "viewer-request"
          function_arn = function_association.value
        }
      }
    }
  }

  dynamic "ordered_cache_behavior" {
    for_each = ["/data/*", "/api/0.1/*"]
    content {
      path_pattern           = ordered_cache_behavior.value
      target_origin_id       = "data"
      viewer_protocol_policy = "redirect-to-https"
      allowed_methods        = ["GET", "HEAD"]
      cached_methods         = ["GET", "HEAD"]
      compress               = true
      cache_policy_id        = aws_cloudfront_cache_policy.origin_headers.id

      dynamic "function_association" {
        for_each = local.function_associations
        content {
          event_type   = "viewer-request"
          function_arn = function_association.value
        }
      }
    }
  }

  # Round 152: a missing file gets the branded page with a real 404, cached
  # about 10 seconds (round 145). The function's own 403s and 410s aren't
  # origin errors, so they're untouched.
  custom_error_response {
    error_code            = 404
    response_code         = 404
    response_page_path    = "/404.html"
    error_caching_min_ttl = 10
  }

  logging_config {
    bucket          = aws_s3_bucket.logs.bucket_domain_name
    include_cookies = false
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = var.certificate_arn == null
    acm_certificate_arn            = var.certificate_arn
    ssl_support_method             = var.certificate_arn == null ? null : "sni-only"
    minimum_protocol_version       = var.certificate_arn == null ? "TLSv1" : "TLSv1.2_2021"
  }

  # Logging needs the log bucket's ACLs enabled first.
  depends_on = [aws_s3_bucket_ownership_controls.logs]
}
