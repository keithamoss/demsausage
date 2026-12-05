# The production read stack (doc 20 D8): the same modules as staging, plus the
# aliases and the production certificate. Written and planned in the week of
# 4 Jan, applied by the release in the switchover window (round 157).

# The certificate lives in infra/cloudflare, which applies from staging, so it
# is issued before production first applies (doc 15 §7.4, round 158).
data "terraform_remote_state" "cloudflare" {
  backend = "s3"

  config = {
    bucket = var.state_bucket
    key    = "cloudflare/terraform.tfstate"
    region = "ap-southeast-2"
  }
}

module "site" {
  source = "../../modules/static_site"

  env = "production"

  # preview. is for the go/no-go checks inside the window and is removed the
  # week after (D6 PR 5); the apex takes over at the DNS flip (D6 PR 4).
  aliases         = ["democracysausage.org", "preview.democracysausage.org"]
  certificate_arn = data.terraform_remote_state.cloudflare.outputs.production_certificate_arn

  # function_arn is set by D5 (the CloudFront Function), as for staging.
}

module "publisher" {
  source = "../../modules/vm_publisher_user"

  env             = "production"
  data_bucket_arn = module.site.data_bucket_arn
}
