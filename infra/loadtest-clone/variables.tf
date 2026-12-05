variable "vm_instance_type" {
  description = "EC2 type matching the production VM's size (the DigitalOcean droplet: same vCPUs and memory), or the size being tried."
  type        = string
}

variable "db_instance_type" {
  description = "EC2 type matching the production database host, or the size being tried. t2.xlarge is what it ran as for federal 2025 (doc 15 inputs §7)."
  type        = string
  default     = "t2.xlarge"
}

variable "db_volume_gb" {
  description = "Size of the database host's disk, in GB."
  type        = number
  default     = 50
}

variable "django_image" {
  description = "The Django image to run: production's, or an amd64 build of staging if production doesn't have A13's slow queue yet."
  type        = string
  default     = "keithmoss/demsausage-django:latest-production"
}

variable "public_site_url" {
  description = "The public site the screenshot job opens in Firefox. Production's is static files on CloudFront after the switchover, so this puts no load on the production VM."
  type        = string
  default     = "https://democracysausage.org"
}

variable "locust_cidr" {
  description = "The only address range that may reach the clone's nginx: the CI runner's own address as a /32, passed by the workflow at run time and never committed."
  type        = string
}
