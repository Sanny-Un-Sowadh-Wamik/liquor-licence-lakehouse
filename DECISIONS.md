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

## ADR-005: Virtualenv lives outside ~/Desktop (2026-12-21)
With the venv on Desktop, pytest took 50 s with ~2% CPU (file I/O stalls); at `~/.venvs/p01-liquor-lakehouse` the same
10 tests take about 1-6 s. The Makefile exports `UV_PROJECT_ENVIRONMENT` for that path. The project is also not
installed as an editable package (macOS marks the editable `.pth` file hidden, so Python ignores it); code runs with
`PYTHONPATH=src` and pytest `pythonpath = ["src"]`.
