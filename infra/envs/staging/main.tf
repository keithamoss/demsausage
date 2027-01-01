# The staging read stack (doc 20 D4): buckets, CloudFront and the VM's
# publishing user, the CloudFront Function (D5), and the staging. alias.

# The secret origin header and the staging certificate come from
# infra/cloudflare, which applies before this root (infra/README.md).
data "terraform_remote_state" "cloudflare" {
  backend = "s3"

  config = {
    bucket = var.state_bucket
    key    = "cloudflare/terraform.tfstate"
    region = "ap-southeast-2"
  }
}

module "function" {
  source = "../../modules/cloudfront_function"

  env                 = "staging"
  origin_header_name  = data.terraform_remote_state.cloudflare.outputs.origin_header_name
  origin_header_value = data.terraform_remote_state.cloudflare.outputs.origin_header_value
}

module "site" {
  source = "../../modules/static_site"

  env          = "staging"
  function_arn = module.function.arn

  # D4 PR 2: CloudFront answers to staging. with the certificate D6 issued.
  # DNS still points at the Pi until D6 PR 2.
  aliases         = ["staging.democracysausage.org"]
  certificate_arn = data.terraform_remote_state.cloudflare.outputs.staging_certificate_arn

  # The AWS firewall. Set to true here first, to check it before production
  # (infra/modules/static_site/waf.tf).
  waf_enabled = false
}

module "publisher" {
  source = "../../modules/vm_publisher_user"

  env             = "staging"
  data_bucket_arn = module.site.data_bucket_arn
}
