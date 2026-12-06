# The shared Cloudflare root (doc 20 D6; doc 15 §7.4). Staging and production
# share one zone, which already holds production's hand-made records and
# settings. This root manages only what it creates below; it never imports or
# changes the other records (doc 22), except the staging. record (D6 PR 2)
# and the apex and www records (D6 PR 4).

locals {
  domain = "democracysausage.org"

  staging_host       = "staging.${local.domain}"
  staging_admin_host = "staging-admin.${local.domain}"
  preview_host       = "preview.${local.domain}"

  # The hostnames served from CloudFront. The apex joined in the DNS flip (D6 PR 4).
  cloudfront_hosts = [local.staging_host, local.preview_host, local.domain]
  cloudfront_hosts_expression = format(
    "(http.host in {%s})",
    join(" ", [for host in local.cloudfront_hosts : "\"${host}\""]),
  )

  # CloudFront's function rejects requests without this header (D5).
  origin_header_name = "X-Origin-Verify"
}

data "terraform_remote_state" "account" {
  backend = "s3"

  config = {
    bucket = var.state_bucket
    key    = "account/terraform.tfstate"
    region = "ap-southeast-2"
  }
}

# Staging's CloudFront name, for the staging. record (D6 PR 2). infra/envs/staging
# applies after this root, so its state must already exist (infra/README.md).
data "terraform_remote_state" "staging" {
  backend = "s3"

  config = {
    bucket = var.state_bucket
    key    = "envs/staging/terraform.tfstate"
    region = "ap-southeast-2"
  }
}

# Production's CloudFront domain, for preview. and the apex (D6 PRs 3 and 4). This state exists
# only once the release has applied infra/envs/production (doc 20 §5.2, step
# 1), so this root can't plan or apply before then.
data "terraform_remote_state" "production" {
  backend = "s3"

  config = {
    bucket = var.state_bucket
    key    = "envs/production/terraform.tfstate"
    region = "ap-southeast-2"
  }
}

# --- ACM certificates, us-east-1 (round 158) ---
# Here rather than in the env roots: CloudFront takes an alias only once its
# certificate is issued, and the production root applies only at the switchover.

resource "aws_acm_certificate" "staging" {
  provider = aws.us_east_1

  domain_name       = local.staging_host
  validation_method = "DNS"
  tags              = { env = "staging" }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_acm_certificate" "production" {
  provider = aws.us_east_1

  domain_name               = local.domain
  subject_alternative_names = [local.preview_host]
  validation_method         = "DNS"
  tags                      = { env = "production" }

  lifecycle {
    create_before_destroy = true
  }
}

locals {
  # One validation record per certificate name, keyed "staging:staging.democracysausage.org".
  acm_validation = merge([
    for cert_key, cert in { staging = aws_acm_certificate.staging, production = aws_acm_certificate.production } : {
      for option in cert.domain_validation_options : "${cert_key}:${option.domain_name}" => option
    }
  ]...)
}

# Not proxied: ACM must see the CNAME itself.
resource "cloudflare_dns_record" "acm_validation" {
  for_each = local.acm_validation

  zone_id = var.zone_id
  name    = trimsuffix(each.value.resource_record_name, ".")
  type    = each.value.resource_record_type
  content = trimsuffix(each.value.resource_record_value, ".")
  ttl     = 60
  proxied = false
  comment = "ACM validation (infra/cloudflare)"
}

resource "aws_acm_certificate_validation" "staging" {
  provider = aws.us_east_1

  certificate_arn = aws_acm_certificate.staging.arn
  validation_record_fqdns = [
    for key, record in cloudflare_dns_record.acm_validation : record.name if startswith(key, "staging:")
  ]
}

resource "aws_acm_certificate_validation" "production" {
  provider = aws.us_east_1

  certificate_arn = aws_acm_certificate.production.arn
  validation_record_fqdns = [
    for key, record in cloudflare_dns_record.acm_validation : record.name if startswith(key, "production:")
  ]
}

# --- staging-backend.: the Pi's write API through its tunnel ---
# Public, not behind Access: writes carry no credentials and test emails link
# here (round 157). Inputs §10 is unanswered, so the tunnel's route is a runbook
# step on the Pi (README) and only the CNAME is here.

resource "cloudflare_dns_record" "staging_backend" {
  zone_id = var.zone_id
  name    = "staging-backend.${local.domain}"
  type    = "CNAME"
  content = "${var.pi_tunnel_id}.cfargotunnel.com"
  ttl     = 1
  proxied = true
  comment = "The Pi's tunnel (infra/cloudflare)"
}

# --- staging.: staging's CloudFront (D6 PR 2, the timed rehearsal of the DNS flip) ---
# The hand-made record pointing at the Pi is imported and changed in place, so
# there's no gap unless the plan shows a replace (README). Behind Access (below).

import {
  for_each = var.staging_record_id == "" ? {} : { this = var.staging_record_id }
  to       = cloudflare_dns_record.staging
  id       = "${var.zone_id}/${each.value}"
}

resource "cloudflare_dns_record" "staging" {
  zone_id = var.zone_id
  name    = local.staging_host
  type    = "CNAME"
  content = data.terraform_remote_state.staging.outputs.cloudfront_domain_name
  ttl     = 1
  proxied = true
  comment = "Staging CloudFront (infra/cloudflare)"
}

# --- The switchover window, step 3 (D6 PR 3) ---
# preview.: production CloudFront, behind Access, for the go/no-go checks
# before the DNS flip. Removed the week after (D6 PR 5).
resource "cloudflare_dns_record" "preview" {
  zone_id = var.zone_id
  name    = local.preview_host
  type    = "CNAME"
  content = data.terraform_remote_state.production.outputs.cloudfront_domain_name
  ttl     = 1
  proxied = true
  comment = "Production CloudFront (infra/cloudflare)"
}

# backend.: Django's write API on the VM (A23), public like staging-backend.
# Proxied, so the rate-limit rule applies. The address comes from a secret,
# never the repo.
resource "cloudflare_dns_record" "backend" {
  zone_id = var.zone_id
  name    = "backend.${local.domain}"
  type    = "A"
  content = var.backend_vm_ip
  ttl     = 1
  proxied = true
  comment = "The production VM (infra/cloudflare)"
}

# --- The switchover window, step 9: the DNS flip (D6 PR 4, round 158) ---
# The hand-made apex and www records are imported and changed in place, as
# PR 2 rehearsed with staging.; with an empty id the record was deleted just
# before the apply and is created instead. A type change (A to CNAME) shows as
# a replace in the plan: a gap of seconds (README).

import {
  for_each = var.apex_record_id == "" ? {} : { this = var.apex_record_id }
  to       = cloudflare_dns_record.apex
  id       = "${var.zone_id}/${each.value}"
}

import {
  for_each = var.www_record_id == "" ? {} : { this = var.www_record_id }
  to       = cloudflare_dns_record.www
  id       = "${var.zone_id}/${each.value}"
}

# Public: no Access. Cloudflare flattens the CNAME at the apex.
resource "cloudflare_dns_record" "apex" {
  zone_id = var.zone_id
  name    = local.domain
  type    = "CNAME"
  content = data.terraform_remote_state.production.outputs.cloudfront_domain_name
  ttl     = 1
  proxied = true
  comment = "Production CloudFront (infra/cloudflare)"

  # Flip only once the secret header covers the apex (CloudFront answers 403
  # without it) and www, which may already follow the apex, redirects.
  depends_on = [cloudflare_ruleset.transform, cloudflare_ruleset.redirect]
}

# Proxied only so the redirect rule below answers it; nothing reaches the apex
# through this record.
resource "cloudflare_dns_record" "www" {
  zone_id = var.zone_id
  name    = "www.${local.domain}"
  type    = "CNAME"
  content = local.domain
  ttl     = 1
  proxied = true
  comment = "Redirected to the apex (infra/cloudflare)"

  depends_on = [cloudflare_ruleset.redirect]
}

# --- Rules (one entry-point ruleset per phase, so each owns its phase) ---

# Production's hand-made rate-limit rule, if any, is replaced: Free allows one
# rule. The cache and transform phases aren't imported, so a hand-made rule
# there makes the create fail rather than being removed (README).
import {
  for_each = var.existing_ratelimit_ruleset_id == "" ? {} : { this = var.existing_ratelimit_ruleset_id }
  to       = cloudflare_ruleset.rate_limit
  id       = "zones/${var.zone_id}/${each.value}"
}

# Round 144: caching follows the origin's Cache-Control; with none, bypass.
resource "cloudflare_ruleset" "cache" {
  zone_id = var.zone_id
  name    = "Cache rules"
  kind    = "zone"
  phase   = "http_request_cache_settings"

  rules = [{
    ref         = "follow_origin_cache_control"
    description = "CloudFront hosts: use Cache-Control if present, bypass if not"
    expression  = local.cloudfront_hosts_expression
    action      = "set_cache_settings"
    action_parameters = {
      cache = true
      edge_ttl = {
        mode = "bypass_by_default"
      }
      browser_ttl = {
        mode = "respect_origin"
      }
    }
  }]
}

# www. to the apex, keeping the path and query string (round 158).
resource "cloudflare_ruleset" "redirect" {
  zone_id = var.zone_id
  name    = "Redirect rules"
  kind    = "zone"
  phase   = "http_request_dynamic_redirect"

  rules = [{
    ref         = "www_to_apex"
    description = "www. to the apex"
    expression  = "(http.host eq \"www.${local.domain}\")"
    action      = "redirect"
    action_parameters = {
      from_value = {
        status_code = 301
        target_url = {
          expression = "concat(\"https://${local.domain}\", http.request.uri.path)"
        }
        preserve_query_string = true
      }
    }
  }]
}

# Round 150: a generated secret, sent to CloudFront on every request. It guards
# against cache bypass and cost, not data; rotating it is a README runbook step.
resource "random_password" "origin_header" {
  length  = 48
  special = false
}

resource "cloudflare_ruleset" "transform" {
  zone_id = var.zone_id
  name    = "Request header transform rules"
  kind    = "zone"
  phase   = "http_request_late_transform"

  rules = [{
    ref         = "origin_secret_header"
    description = "CloudFront hosts: the secret origin header (round 157)"
    expression  = local.cloudfront_hosts_expression
    action      = "rewrite"
    action_parameters = {
      headers = {
        (local.origin_header_name) = {
          operation = "set"
          value     = random_password.origin_header.result
        }
      }
    }
  }]
}

# Free plan: one rule, path and Verified Bot only (no hostname), counted by IP,
# 10-second period and block. It matches only the public submit, edit and
# opt-out paths, so admin triage isn't counted (round 159). It applies to
# staging and production at once.
resource "cloudflare_ruleset" "rate_limit" {
  zone_id = var.zone_id
  name    = "Rate limiting rules"
  kind    = "zone"
  phase   = "http_ratelimit"

  rules = [{
    ref         = "public_writes"
    description = "Public writes: 5 requests per 10 seconds per IP"
    expression = join(" or ", [
      "(http.request.uri.path eq \"/api/0.1/stalls/\")",
      "(http.request.uri.path contains \"update_and_resubmit\")",
      "(http.request.uri.path eq \"/api/0.1/mail/opt_out/\")",
    ])
    # Free plan: a custom block response (status, body) needs Pro or above,
    # so blocked requests get Cloudflare's default rate-limit response.
    action = "block"
    ratelimit = {
      characteristics     = ["ip.src", "cf.colo.id"]
      period              = 10
      requests_per_period = 5
      mitigation_timeout  = 10
    }
  }]
}

# Round 144. The zone's other settings stay hand-managed until after NSW.
resource "cloudflare_zone_setting" "always_online" {
  zone_id    = var.zone_id
  setting_id = "always_online"
  value      = "off"
}

# --- Cloudflare Access on the staging and preview hostnames ---
# staging-backend. stays public (above). Strict service-token authentication
# stays off, or Access won't return the CF_Authorization cookie A24 uses.

# The allowed emails live in a hand-made Access group (README), so they
# never enter Terraform state; the policy references the group by id.
resource "cloudflare_zero_trust_access_policy" "allowlist" {
  account_id = var.account_id
  name       = "demsausage: allowed emails"
  decision   = "allow"
  include    = [{ group = { id = var.access_allowed_group_id } }]
}

resource "cloudflare_zero_trust_access_policy" "service_token" {
  account_id = var.account_id
  name       = "demsausage: automated tests service token"
  decision   = "non_identity"
  include    = [{ service_token = { token_id = var.access_service_token_id } }]
}

locals {
  # The service token gets through on staging. only (round 158).
  access_apps = {
    staging       = { host = local.staging_host, service_token = true }
    staging_admin = { host = local.staging_admin_host, service_token = false }
    preview       = { host = local.preview_host, service_token = false }
  }
}

resource "cloudflare_zero_trust_access_application" "this" {
  for_each = local.access_apps

  account_id       = var.account_id
  name             = "demsausage ${each.value.host}"
  type             = "self_hosted"
  domain           = each.value.host
  session_duration = "24h"

  policies = concat(
    [{ id = cloudflare_zero_trust_access_policy.allowlist.id, precedence = 1 }],
    each.value.service_token ? [{ id = cloudflare_zero_trust_access_policy.service_token.id, precedence = 2 }] : [],
  )
}

# --- Logpush: every HTTP request, every field, to infra/account's bucket ---
# Two applies: the first writes the ownership-challenge file to the bucket; the
# maintainer reads it and sets LOGPUSH_OWNERSHIP_CHALLENGE; the second creates
# the job (README).

locals {
  logpush_destination = "s3://${data.terraform_remote_state.account.outputs.logpush_bucket_name}/http_requests/{DATE}?region=ap-southeast-2"
}

resource "cloudflare_logpush_ownership_challenge" "http_requests" {
  zone_id          = var.zone_id
  destination_conf = local.logpush_destination
}

data "cloudflare_logpush_dataset_field" "http_requests" {
  zone_id    = var.zone_id
  dataset_id = "http_requests"
}

# Logpush gzips the files it writes to S3.
resource "cloudflare_logpush_job" "http_requests" {
  count = var.logpush_ownership_challenge == "" ? 0 : 1

  zone_id             = var.zone_id
  name                = "http-requests-to-s3"
  dataset             = "http_requests"
  destination_conf    = local.logpush_destination
  ownership_challenge = var.logpush_ownership_challenge
  enabled             = true

  output_options = {
    field_names      = sort(keys(data.cloudflare_logpush_dataset_field.http_requests.fields))
    output_type      = "ndjson"
    timestamp_format = "rfc3339"
  }
}
