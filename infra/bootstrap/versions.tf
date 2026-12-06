terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # The bucket is passed at init (-backend-config="bucket=..."): it was made by
  # hand in doc 19 step 5. Each root's key is its path under infra/.
  backend "s3" {
    key          = "bootstrap/terraform.tfstate"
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
      # Doc 19 §7: env is staging or production on everything. These
      # account-wide roles guard production; each role overrides it below.
      env = "production"
    }
  }
}
