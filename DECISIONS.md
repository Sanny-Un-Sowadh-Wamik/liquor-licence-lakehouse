# Decisions

## ADR-001: Do not auto-download files that robots.txt disallows (2026-12-21)
The monthly licence files sit on hosts whose robots.txt disallows generic crawlers from the file paths
(www.vic.gov.au: `*.xls*`/`*.csv`; content.vic.gov.au: everything). The project rule is to respect robots.txt,
so no file bodies were downloaded. Pending owner decision: (a) owner downloads the files by hand in a browser
into `data/raw/`, (b) ask the publisher for bulk/permission, or (c) owner explicitly waives the rule.
Note: HEAD requests (headers only, no body) were sent to all 59 file URLs to read sizes/status before robots.txt
had been read; no further requests will be made to those paths.

### Update (2026-12-21): owner waived the robots.txt rule for these files
The owner explicitly waived the robots.txt rule for the 59 monthly licence files (CC BY 4.0, public, published
by Liquor Control Victoria). Conditions I apply: only the URLs in `manifest/sources.csv`, one request at a time,
at least 2 s between requests (the Crawl-delay declared by www.vic.gov.au), identifiable User-Agent, each file
fetched once (skipped if already present with a recorded SHA-256), no retries in a loop. The waiver covers these
files only; the `/api/` paths on discover.data.vic.gov.au stay unused.

## ADR-002: DuckDB + Parquet for the local pipeline; Spark/Delta deferred (2026-12-21)
Each month is ~24k rows, so the full history (~1.4M rows) fits on a laptop. Milestone 1 uses pandas + pyarrow
Parquet with DuckDB for queries. Spark/Delta/Databricks are treated as the cloud deployment profile
(milestone 6) and need owner approval for any Azure resource. Revisit when SCD2 is built (milestone 3).

## ADR-003: `After 11 pm` is a closing-time code, not a boolean (2026-12-21)
Observed in 2022-01: 0 = ordinary hours, 1 = trading to midnight, 2 = to 1am, 4, 6, 24, plus 88 (pre-retail)
and 99 (not applicable), paired with the `Trading Hours` text. Silver keeps the raw code in `after_11pm`.
The meaning is inferred from the pairing, not from publisher documentation, so it must be verified before P04 uses
it. Layout 4 (2026-06 onward) drops the column; a derivation from the `Trading Hours` text is needed (milestone 2).

## ADR-004: Quarantine only hard failures (2026-12-21)
Quarantined (row not loaded): licence_num missing/non-numeric, duplicate licence_num in a month (first kept),
missing category. Soft failures null the field and set `dq_flags`: postcode not 4 digits (e.g. code `0`, 436 rows
in 2022-01), lat/lon outside Victoria's bounding box, capacity non-numeric or negative. Reason: dropping a licence
for a bad postcode would distort counts. Real-data check so far: 0 rows quarantined in the four months tested.

## ADR-005: Virtualenv, tool caches and data live outside ~/Desktop (2026-12-21)
Root cause found in Milestone 2: iCloud Drive "Desktop" sync was evicting files (`ls -lO` shows `dataless`), on a disk
that is 96% full. Reads of evicted files stalled, and several freshly written Parquet files read back truncated
("magic bytes not found in footer"). Mitigations: venv, ruff/mypy/pytest caches under `~/.venvs` and `~/.cache`;
the git-ignored `data/` directory is a symlink to `~/.local/share/p01-liquor-lakehouse/data` (raw files were copied
across and re-verified against the SHA-256 values in `manifest/downloads.csv`: 56/56 matched); every Parquet write
is now verified (row count read back from the footer) before it replaces a partition, and an unreadable existing
partition is rebuilt rather than trusted. Earlier measurement: with the venv on Desktop, pytest took 50 s at ~2% CPU; at `~/.venvs/p01-liquor-lakehouse` the same
10 tests take about 1-6 s. The Makefile exports `UV_PROJECT_ENVIRONMENT` for that path. The project is also not
installed as an editable package (macOS marks the editable `.pth` file hidden, so Python ignores it); code runs with
`PYTHONPATH=src` and pytest `pythonpath = ["src"]`.

## ADR-006: Silver standardisation rules (2026-12-21)
Category: matched case/whitespace/apostrophe-insensitively to the 14 known categories (`standards.CATEGORIES`);
`On-premises Licence` (12 rows) folds into `On-Premises Licence`. An unknown category is kept and flagged
`category_unknown` (the check alerts), never dropped. Suburb: upper-cased; the placeholder `[Not applicable] -`
(17,476 rows over 56 months) becomes null with flag `suburb_not_applicable`. Council: upper-cased and the 2025-11
rename mapped to the current name (`MORELAND CITY COUNCIL` -> `MERRI-BEK CITY COUNCIL`), original kept in
`council_raw`, so a rename does not appear as a licence change in SCD2. Region/Metro-Regional left as published.

## ADR-007: `trades_after_11pm` derived for 2026-06 onward (2026-12-21)
The publisher dropped `After 11 pm` and `Gaming` from 2026-06. Silver adds `trades_after_11pm` (boolean) and
`after_11pm_source` (`source_code` or `derived_from_trading_hours`). Rule: codes 1-8 and 24 = true; 0, 88, 99 = false;
when the code is absent, true iff `Trading Hours` is one of "Trading to 12 midnight/1am...7am" or "Trading 24 hours".
`tests/test_real_data.py` asserts that this text rule reproduces the code-based flag on every row of the months that
carry both (the two are 100% consistent). Caveats: the code meanings are inferred, not published; "Trade to midnight"
is counted false because the source code for it is 99. `Gaming` cannot be derived and stays null from 2026-06.

## ADR-008: Row-count alerts, July dips and file-title mismatch (2026-12-21)
The month-over-month tolerance is 3% and alerts never fail a run. It fires every July (2022-07 -3.0%, 2023-07 -3.6%,
2024-07 -4.8%, 2025-07 -3.3%, 2026-07 -4.9%). The recurrence suggests an annual lapse/renewal effect at the financial
year end, which is a hypothesis, not confirmed. The 2022-07 file's own title says 31/07/2021 while DataVic labels it
July 2022; its row count (24,603) fits between 2022-06 and 2022-08, so the DataVic month label is trusted and the
mismatch is reported by `file_title_matches_snapshot_month`. 2022-03 (csv) has no title row.
