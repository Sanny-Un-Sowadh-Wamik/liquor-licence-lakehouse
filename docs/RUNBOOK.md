# Runbook

| Situation | Action |
|---|---|
| First run on a new machine | `make setup`, `make fetch` (needs the robots waiver, see ADR-001), `make demo` |
| No raw files, just want to see it work | `make demo-sample` (pseudonymised sample, about 17k rows, under a minute) |
| New month published | `P01_ALLOW_ROBOTS_DISALLOWED_FILES=1 make monthly` (or let the Airflow DAG run on the 10th) |
| Rebuild a range | `make backfill FROM=2022-01 TO=2026-11` |
| A month fails ingest | Check `data/orchestration_log.jsonl`; `Parquet ... truncated` means a file-system problem (see ADR-005); re-run, bronze is idempotent by SHA-256 |
| Schema drift error (`required columns missing`, `both map to`) | Add the new header to `schema.ALIASES`, add a layout fixture in `tests/conftest.py` |
| `category_in_allowed_list` alert | A new licence category appeared: add it to `standards.CATEGORIES`, `dim_category` groups and dbt tests |
| `event_volume_waves` alert | Inspect the month in `docs/dq_report.md`; waves are publisher recodes or the annual July clear-out (ADR-012, ADR-013, ADR-014) |
| Missing month at the source | Expected for 2022-05, 2024-05, 2025-03; the gap is handled, nothing to do |
| dbt test fails | `cd dbt && dbt build --profiles-dir . --select <model>`; sums in `assert_mart_active_equals_snapshot_rows` must match the fact |

Idempotency: re-running any month with an unchanged source file is a no-op (`status: skipped`).
Data lives outside the repository tree: `data/` is a symlink to `~/.local/share/p01-liquor-lakehouse/data`.
