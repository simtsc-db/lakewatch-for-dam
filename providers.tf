terraform {
  required_version = ">= 1.7"
  required_providers {
    databricks = {
      source  = "databricks/databricks"
      version = "~> 1.142" # first release with Lakewatch resources
    }
    external = {
      source  = "hashicorp/external"
      version = "~> 2.3"
    }
  }
  # Local state, gitignored. For a team, switch to a remote backend (S3, azurerm, gcs, ...) via -backend-config.
  backend "local" {
    path = "state/lakewatch-dam.tfstate.json"
  }
}

provider "databricks" {
  profile = var.profile
  # Explicit, because the CLI profile's workspace_id can be stale.
  workspace_id = var.workspace_id
}
