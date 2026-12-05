variable "state_bucket" {
  description = "Name of the hand-made Terraform state bucket (doc 19 step 5)."
  type        = string
}

variable "site_buckets" {
  description = "Site bucket name per environment, which the site-deploy roles may write (D4 creates the buckets, D7 deploys to them)."
  type = object({
    staging    = string
    production = string
  })
}
