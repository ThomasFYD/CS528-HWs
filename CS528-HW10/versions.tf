terraform {
  required_version = ">= 1.12.2, < 2.0.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "7.12.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "3.7.2"
    }
  }
}
provider "google" {
  project = var.project
  region  = var.region
}
variable "project" { type = string }
variable "source_bucket" { type = string }
variable "region" {
  type    = string
  default = "us-central1"
}
variable "zone_suffixes" {
  type    = list(string)
  default = ["a", "c"]
  validation {
    condition     = length(var.zone_suffixes) == 2 && length(distinct(var.zone_suffixes)) == 2 && alltrue([for s in var.zone_suffixes : can(regex("^[a-z]$", s))])
    error_message = "Choose two distinct zone suffixes in the selected region."
  }
}
resource "random_id" "run" { byte_length = 4 }
locals {
  name  = "hw10-${random_id.run.hex}"
  zones = { for i, slot in ["a", "b"] : slot => "${var.region}-${var.zone_suffixes[i]}" }
  roles = toset(["web", "listener"])
  files = toset(["web_server.py", "database.py", "reporter.py", "request_data.py", "requirements.txt", "listener-requirements.txt"])
}
