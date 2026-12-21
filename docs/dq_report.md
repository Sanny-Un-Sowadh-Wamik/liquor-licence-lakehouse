# Data-quality report

Generated 2026-12-21T13:00:56+00:00 UTC on Darwin arm64, Python 3.13.13 by `make report`.

## Row counts by layer

| layer | rows |
|---|---|
| bronze | 1,332,379 |
| silver | 1,332,379 |
| quarantine | 0 |
| gold versions (dim_licence) | 57,110 |
| gold events | 67,105 |

56 snapshot months (2022-01 to 2026-11), 32,668 distinct licences, 23,408 current.

## Rule results

| status | rule | detail |
|---|---|---|
| ALERT | `no_snapshot_month_missing` | 3 missing of 59 expected: ['2022-05', '2024-05', '2025-03'] |
| PASS | `unique_licence_month` | 0 duplicated (licence_num, snapshot_month) keys |
| ALERT | `row_count_mom_within_tolerance` | 5 months move more than 3% |
| PASS | `category_in_allowed_list` | 0 rows outside the 14 known categories |
| ALERT | `soft_rule_flags` | rows nulled/flagged by soft rules: {'suburb_not_applicable': 17476, 'postcode_invalid': 18449, 'latlon_outside_vic': 18} |
| PASS | `postcode_4_digits_or_null` | 0 malformed postcodes in silver |
| ALERT | `file_title_matches_snapshot_month` | 1 files whose in-file title date differs from the DataVic month label: [('2022-07', '2021-07')] |
| ALERT | `event_volume_waves` | 17 (month, event type) pairs far above their median volume |

## dbt build

11 models and 29 tests run: 40 passed, 0 failed.

## Event-volume waves (flagged `in_event_wave`; treat with care in churn analysis)

| month | event type | events |
|---|---|---|
| 2022-07 | changed_capacity | 242 |
| 2022-07 | changed_licensee | 1,160 |
| 2022-07 | closed | 1,339 |
| 2022-08 | changed_capacity | 278 |
| 2022-08 | changed_licensee | 1,359 |
| 2022-08 | closed | 2,237 |
| 2022-08 | opened | 1,533 |
| 2022-11 | closed | 1,276 |
| 2022-11 | opened | 1,341 |
| 2023-07 | closed | 952 |
| 2024-07 | closed | 1,239 |
| 2024-10 | changed_capacity | 3,135 |
| 2025-07 | closed | 907 |
| 2026-04 | changed_hours | 4,129 |
| 2026-07 | changed_hours | 756 |
| 2026-07 | closed | 1,293 |
| 2026-09 | changed_hours | 895 |

Status meanings: PASS = rule holds; ALERT = review, run continues; FAIL = run is invalid.
