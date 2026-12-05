# The one CloudFront Function (doc 15 §4.3; doc 20 D5), built from
# infra/cloudfront-function/index.js with the secret header and the compat
# route table filled in. static_site attaches it to every behaviour.

resource "aws_cloudfront_function" "this" {
  name    = "demsausage-${var.env}-viewer-request"
  runtime = "cloudfront-js-2.0"
  comment = "Secret header check, /api/0.1 rewrites, 410s and app routes"
  publish = true

  # jsonencode makes each value a valid JavaScript literal. CloudFront
  # lower-cases header names in the event, so the name is lower-cased here.
  code = templatefile("${path.module}/../../cloudfront-function/index.js", {
    origin_header_name  = jsonencode(lower(var.origin_header_name))
    origin_header_value = jsonencode(var.origin_header_value)
    routes              = jsonencode(jsondecode(file("${path.module}/../../cloudfront-function/publish_keys.json")).routes)
  })
}
