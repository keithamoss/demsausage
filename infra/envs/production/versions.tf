terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # The bucket is passed at init (-backend-config="bucket=..."), as for every
  # root (infra/README.md).
  backend "s3" {
    key          = "envs/production/terraform.tfstate"
    region       = "ap-southeast-2"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = "ap-southeast-2"

  default_tags {
    tags = {
      project = "demsausage"
      env     = "production"
    }
  }
}
