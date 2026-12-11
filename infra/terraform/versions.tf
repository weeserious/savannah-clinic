terraform {
  # 1.10+ for S3-native state locking (use_lockfile), no DynamoDB table needed.
  required_version = ">= 1.10"

  # State lives in S3 (created by ../terraform-state), encrypted, versioned and
  # locked so two applies can't run at once. The bucket name includes the AWS
  # account id, so it's passed at init time:
  #   terraform init -backend-config="bucket=sav-tfstate-<account-id>"
  backend "s3" {
    key          = "savannah-clinic/terraform.tfstate"
    region       = "af-south-1"
    encrypt      = true
    use_lockfile = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region

  # Every resource gets these tags, which makes cost tracking and cleanup easy.
  default_tags {
    tags = {
      Project   = "savannah-clinic"
      ManagedBy = "terraform"
    }
  }
}
