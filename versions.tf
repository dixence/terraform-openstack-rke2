# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

terraform {
  required_version = ">= 1.10"

  required_providers {
    random = {
      source  = "hashicorp/random"
      version = ">= 3"
    }
    null = {
      source  = "hashicorp/null"
      version = ">= 3"
    }
    openstack = {
      source  = "terraform-provider-openstack/openstack"
      version = ">= 3"
    }
    tls = {
      source  = "hashicorp/tls"
      version = ">= 4"
    }
  }
}
