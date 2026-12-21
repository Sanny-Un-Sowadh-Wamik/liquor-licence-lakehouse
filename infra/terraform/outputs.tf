output "storage_account_name" {
  value = azurerm_storage_account.lake.name
}

output "dfs_endpoint" {
  value = azurerm_storage_account.lake.primary_dfs_endpoint
}

output "layers" {
  value = [for f in azurerm_storage_data_lake_gen2_filesystem.layer : f.name]
}
