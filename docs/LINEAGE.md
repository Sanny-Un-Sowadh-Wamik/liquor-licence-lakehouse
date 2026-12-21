# Lineage

```mermaid
flowchart LR
  A[DataVic month files<br/>xlsx/csv] -->|download.py, SHA-256| B[(bronze<br/>per month Parquet)]
  B -->|schema.py + silver.py| C[(silver<br/>one row per licence-month)]
  B -->|rejected rows| Q[(quarantine)]
  C -->|gold.py| D[dim_licence SCD2]
  C --> E[fact_licence_snapshot]
  D --> F[fact_licence_event]
  C --> G[dim_suburb / dim_category / dim_date]
  D & E & F & G -->|dbt| H[mart_licences_by_suburb_month]
  D & E & F & G -->|dbt| I[mart_net_openings_by_suburb_month]
  E & D -->|dbt| J[mart_late_night_by_council_month]
  E & D -->|dbt| K[mart_capacity_by_category_month]
  C -->|checks.py| R[docs/dq_report.md]
  F -->|checks.py waves| R
```

Column-level rules live in `docs/SCHEMA.md` (generated) and `DECISIONS.md` (ADR-006 to ADR-013).
