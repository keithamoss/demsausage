# The AWS firewall, turned on around an election (var.waf_enabled). About US$7 a
# month plus US$0.60 per million requests; nothing when off. AWS maintains the rules.
#
# It sees what Cloudflare passes on to CloudFront: the site, its data and the old
# search. Stall submissions and admin go from Cloudflare to the VM, so it never
# sees those. Nor the visitor's address, so IP-based rules are no use here.
resource "aws_wafv2_web_acl" "this" {
  count = var.waf_enabled ? 1 : 0

  name   = "demsausage-${var.env}"
  scope  = "CLOUDFRONT"
  region = "us-east-1" # Where AWS keeps every CloudFront firewall.

  default_action {
    allow {}
  }

  rule {
    name     = "common"
    priority = 1

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesCommonRuleSet"

        # External API users' searches list every booth in an electorate, which
        # can pass the 2,048-character limit, and some send no user agent. Count
        # these, don't block them.
        dynamic "rule_action_override" {
          for_each = ["SizeRestrictions_QUERYSTRING", "NoUserAgent_HEADER"]
          content {
            name = rule_action_override.value
            action_to_use {
              count {}
            }
          }
        }
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "common"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "known-bad-inputs"
    priority = 2

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesKnownBadInputsRuleSet"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "known-bad-inputs"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "demsausage-${var.env}"
    sampled_requests_enabled   = true
  }

  # Turning it off: detach it from CloudFront first, then delete it. AWS refuses
  # to delete one that's in use.
  lifecycle {
    create_before_destroy = true
  }
}
