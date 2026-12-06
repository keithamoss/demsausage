# CI sets these from repository variables and secrets (infra/README.md). None
# of them is committed.

variable "state_bucket" {
  description = "The Terraform state bucket, to read infra/account's outputs."
  type        = string
}

variable "zone_id" {
  description = "Zone id of democracysausage.org."
  type        = string
}

variable "account_id" {
  description = "Cloudflare account id, for Access (its policies are account-level)."
  type        = string
}

variable "pi_tunnel_id" {
  description = "Id of the Pi's Cloudflare Tunnel, for the staging-backend. CNAME."
  type        = string
}

variable "access_allowed_group_id" {
  description = "Id of the hand-made Access group whose members are let through Access on the staging and preview hostnames (README)."
  type        = string
}

variable "access_service_token_id" {
  description = "Id of the hand-made Access service token for automated tests on staging (doc 19 §9)."
  type        = string
}

variable "logpush_ownership_challenge" {
  description = "The token in Logpush's ownership-challenge file. Empty until the maintainer reads it after the first apply; the Logpush job is created once it's set."
  type        = string
  default     = ""
}

variable "existing_ratelimit_ruleset_id" {
  description = "Id of the zone's existing rate-limiting entry-point ruleset, if production already has one, so Terraform imports it instead of failing to create it. Free allows one rule, so the rule here replaces the hand-made one."
  type        = string
  default     = ""
}

variable "staging_record_id" {
  description = "Id of the hand-made staging. record, so Terraform imports it instead of failing to create a duplicate. Empty if it was deleted just before the apply."
  type        = string
  default     = ""
}

variable "backend_vm_ip" {
  description = "The production VM's IPv4 address, for the proxied backend. record. Kept out of the repo and out of plans."
  type        = string
  sensitive   = true
}

variable "apex_record_id" {
  description = "Id of the hand-made apex record pointing at the VM, so Terraform imports it instead of failing to create a duplicate. Empty if it was deleted just before the apply."
  type        = string
  default     = ""
}

variable "www_record_id" {
  description = "Id of the hand-made www record, so Terraform imports it instead of failing to create a duplicate. Empty if it was deleted just before the apply."
  type        = string
  default     = ""
}
