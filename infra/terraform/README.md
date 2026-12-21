# Cloud deployment profile (Azure, storage only)

Nothing in this folder has been applied. The owner must approve any Azure resource first (see `DECISIONS.md`).
`terraform validate` runs in CI; `terraform plan` needs credentials and is deliberately not run there.

Running cost: Standard LRS storage for the Parquet layers (sizes are in `docs/results.json`) is a few cents a month at list prices;
no compute resources are defined. A budget alert is part of the module.

```bash
cd infra/terraform
export TF_VAR_subscription_id=...   # from `az account show`, never committed
terraform init && terraform plan
```
