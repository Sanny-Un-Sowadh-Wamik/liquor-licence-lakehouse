# Results

Generated from `docs/results.json` and `docs/benchmark.json`.

| Metric | Value |
|---|---|
| Monthly snapshots ingested | 56 (2022-01 to 2026-11); 3 months have no source file |
| Rows (bronze / silver / quarantined) | 1,332,379 / 1,332,379 / 0 |
| Distinct licences / current | 32,668 / 23,408 |
| SCD2 versions in `dim_licence` | 57,110 |
| Events | 67,105 (opened 34,783, closed 11,375, licensee 9,512, hours 6,342, capacity 4,996, category 97) |
| Event-volume waves flagged | 17 (month, event type) pairs |
| dbt | 11 models, 29 tests, 0 failing |
| Cosmetic share of raw version changes | 32.0% (32,816 raw vs 22,327 after normalisation) |
| Python tests | 58 |
| Cold run from raw (8 cores, 4 workers) | 120.9 s: ingest 67.9 s, gold 7.66 s, dbt 45.27 s, checks 0.11 s |
| Size on disk | raw 291.4 MB, silver 123.9 MB, gold 7.6 MB |
| Peak memory (parent process, whole run) | 2,353 MB |
| Cloud cost | $0.00 (local run: no cloud resources were created) |
