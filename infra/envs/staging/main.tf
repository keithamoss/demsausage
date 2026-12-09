# The staging read stack (doc 20 D4): buckets, CloudFront and the VM's
# publishing user. The alias and certificate come in D4 PR 2, the function in D5.

module "site" {
  source = "../../modules/static_site"

  env = "staging"
}

module "publisher" {
  source = "../../modules/vm_publisher_user"

  env             = "staging"
  data_bucket_arn = module.site.data_bucket_arn
}
