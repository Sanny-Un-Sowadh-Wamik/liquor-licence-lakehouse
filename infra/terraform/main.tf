terraform {
  required_version = ">= 1.6"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

provider "azurerm" {
  features {}
  # Subscription is taken from ARM_SUBSCRIPTION_ID / `az login`; nothing is stored in this repo.
  subscription_id = var.subscription_id
}

# Deployment profile for the lakehouse: ADLS Gen2 with one container per medallion layer.
# Cost design: Standard LRS storage only, no compute (no Databricks cluster, no VM). The local
# pipeline (`make demo`) is the primary mode; this module only gives the layers a cloud home.
resource "azurerm_resource_group" "lakehouse" {
  name     = "rg-${var.project}-${var.environment}"
  location = var.location
  tags     = local.tags
}

resource "azurerm_storage_account" "lake" {
  name                            = lower(replace("st${var.project}${var.environment}", "-", ""))
  resource_group_name             = azurerm_resource_group.lakehouse.name
  location                        = azurerm_resource_group.lakehouse.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  account_kind                    = "StorageV2"
  is_hns_enabled                  = true # ADLS Gen2
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false # Entra ID auth only; no account keys to leak
  tags                            = local.tags

  blob_properties {
    delete_retention_policy {
      days = 7
    }
  }
}

resource "azurerm_storage_data_lake_gen2_filesystem" "layer" {
  for_each           = toset(["raw", "bronze", "silver", "gold"])
  name               = each.key
  storage_account_id = azurerm_storage_account.lake.id
}

# Raw files are re-downloadable, so they move to Cool after 30 days and are removed after 365.
resource "azurerm_storage_management_policy" "raw_lifecycle" {
  storage_account_id = azurerm_storage_account.lake.id
  rule {
    name    = "raw-tiering"
    enabled = true
    filters {
      prefix_match = ["raw/"]
      blob_types   = ["blockBlob"]
    }
    actions {
      base_blob {
        tier_to_cool_after_days_since_modification_greater_than = 30
        delete_after_days_since_modification_greater_than       = 365
      }
    }
  }
}

# Hard cap on spend: alert before the free allowance is exceeded.
resource "azurerm_consumption_budget_resource_group" "cap" {
  name              = "budget-${var.project}-${var.environment}"
  resource_group_id = azurerm_resource_group.lakehouse.id
  amount            = var.monthly_budget_aud
  time_grain        = "Monthly"

  time_period {
    start_date = var.budget_start_date
  }

  notification {
    enabled        = true
    threshold      = 80
    operator       = "GreaterThan"
    contact_emails = var.alert_emails
  }
}

locals {
  tags = {
    project     = var.project
    environment = var.environment
    managed_by  = "terraform"
    data        = "public-cc-by-4.0"
  }
}
