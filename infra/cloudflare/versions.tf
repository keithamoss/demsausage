terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }

  # The bucket is passed at init (-backend-config="bucket=..."), as for every
  # root (infra/README.md).
  backend "s3" {
    key          = "cloudflare/terraform.tfstate"
    region       = "ap-southeast-2"
    encrypt      = true
    use_lockfile = true
  }
}

# Reads CLOUDFLARE_API_TOKEN: the read-only token in plans, the edit token in
# the apply job (doc 19 §9).
provider "cloudflare" {}

# Only for reading infra/account's state; this root creates nothing in Sydney.
provider "aws" {
  region = "ap-southeast-2"

  # Doc 19 §7: this root is shared by both environments; each certificate
  # sets its own env.
  default_tags {
    tags = {
      project = "demsausage"
      env     = "shared"
    }
  }
}

# CloudFront only takes ACM certificates from us-east-1.
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"

  # Doc 19 §7: this root is shared by both environments; each certificate
  # sets its own env.
  default_tags {
    tags = {
      project = "demsausage"
      env     = "shared"
    }
  }
}
