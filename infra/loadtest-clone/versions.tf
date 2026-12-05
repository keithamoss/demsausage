terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # The bucket is passed at init (-backend-config="bucket=..."), as for every
  # root (infra/README.md). The state lives only while the clone does.
  backend "s3" {
    key          = "loadtest-clone/terraform.tfstate"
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
      env     = "staging"
      purpose = "loadtest-clone"
    }
  }
}
