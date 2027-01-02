# The staging read stack (doc 20 D4): buckets, CloudFront and the VM's
# publishing user, and the CloudFront Function (D5). The alias and certificate
# come in D4 PR 2.

# The secret origin header comes from infra/cloudflare, which applies before
# this root (infra/README.md).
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
}

module "publisher" {
  source = "../../modules/vm_publisher_user"

  env             = "staging"
  data_bucket_arn = module.site.data_bucket_arn
}
