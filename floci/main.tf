terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = "eu-central-1"
}

variable "semester" {
  type        = string
  description = "Semester label (TF_VAR_semester)."
  nullable    = false

  validation {
    condition     = can(regex("^[A-Za-z0-9-]+$", var.semester))
    error_message = "The semester label must contain only letters, digits, or hyphens."
  }
}

variable "team_id" {
  type        = string
  description = "Team identifier (TF_VAR_team_id)."
  nullable    = false

  validation {
    condition     = can(regex("^[A-Za-z0-9-]+$", var.team_id))
    error_message = "The team identifier must contain only letters, digits, or hyphens."
  }
}

locals {
  bucket_name = "tbd-${lower(var.semester)}-${lower(var.team_id)}-floci"
}

resource "aws_s3_bucket" "floci" {
  bucket = local.bucket_name

  lifecycle {
    precondition {
      condition     = length(local.bucket_name) <= 63
      error_message = "The generated bucket name must be at most 63 characters."
    }
  }
}
