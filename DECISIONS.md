# Decisions

## ADR-001: Do not auto-download files that robots.txt disallows (2026-12-21)
The monthly licence files sit on hosts whose robots.txt disallows generic crawlers from the file paths
(www.vic.gov.au: `*.xls*`/`*.csv`; content.vic.gov.au: everything). The project rule is to respect robots.txt,
so no file bodies were downloaded. Options at the time: (a) download the files by hand in a browser
into `data/raw/`, (b) ask the publisher for bulk access or permission, or (c) make an explicit, documented exception.
Note: HEAD requests (headers only, no body) were sent to all 59 file URLs to read sizes/status before robots.txt
had been read; no further requests will be made to those paths.

### Update (2026-12-21): a documented exception to the robots.txt rule
I chose to make an explicit exception for the 59 monthly licence files (CC BY 4.0, public, published
by Liquor Control Victoria). Conditions I apply: only the URLs in `manifest/sources.csv`, one request at a time,
at least 2 s between requests (the Crawl-delay declared by www.vic.gov.au), identifiable User-Agent, each file
fetched once (skipped if already present with a recorded SHA-256), no retries in a loop. The exception covers these
files only; the `/api/` paths on discover.data.vic.gov.au stay unused.

## ADR-002: DuckDB + Parquet for the local pipeline; Spark/Delta deferred (2026-12-21)
Each month is ~24k rows, so the full history (~1.4M rows) fits on a laptop. Milestone 1 uses pandas + pyarrow
Parquet with DuckDB for queries. Spark/Delta/Databricks are treated as the cloud deployment profile
(milestone 6) and need my explicit approval for any Azure resource. Revisit when SCD2 is built (milestone 3).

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

## ADR-009: What starts a new SCD2 version (2026-12-21)
`change_hash` covers licensee, trading name, category, trading-hours class, capacity, address, suburb and postcode,
all normalised (punctuation, case, street-type abbreviations, trading-hours wording). It deliberately excludes
council, region, metro/regional, latitude/longitude, gaming and the raw hours text, which are carried as
latest-in-version values. Evidence from `scripts/profile_field_changes.py` (1,297,596 consecutive month pairs):
`gaming` changed 23,850 times (23,836 at the 2026-06 layout change, when the column vanished); lat/lon changed
about 11,000 times, almost all geocoder refreshes (2,283 gained, 2,319 lost, 6,407 moved); region changed 709 times
(555 in 2025-11, a reclassification to "NORTH WEST"). Versioning on these would have fabricated thousands of
licence changes. The late-night flag cannot cause a layout artefact because versions use the hours class, not the
`After 11 pm` column.

## ADR-010: Gaps in the timeline are not closures (2026-12-21)
The three months without a file are not observations. A licence present on both sides of one stays a single spell.
Events whose preceding calendar month was never observed carry `month_uncertain = true`. Event month is always the
first observed month showing the event. Closures use the first observed month in which the licence is absent.

## ADR-011: False-change measurement (2026-12-21)
Over consecutive observed months, version-defining fields differ in 32,816 licence-month transitions when compared
as published, and in 23,748 after normalisation: 9,068 (27.6%) of raw changes were cosmetic (casing, punctuation,
"PL" vs "PLACE", "Ordinary" vs "Ordinary trading hours"). This is the cosmetic share, not a true false-positive
rate: there is no ground truth, and some of the remaining changes (for example a suburb changing together with
licensee and address) may be mis-keyed or re-used numbers. Only 10 of 2,115 reopened licences have both licensee
and address different across the gap, so number re-use looks rare for ordinary reopenings.

## ADR-012: Closures are often temporary, and the 2022-11 re-issue wave (2026-12-21)
3,034 of 11,375 closure events are followed by the same licence number reopening (reopens are marked `is_reopen`),
and closures spike every July (lapse and renewal). Use `is_reopen = false` when counting new licences; treat
closures as "disappeared from the register", not "went out of business". In 2022-11 about 1,258 Limited
Licences closed while about 1,210 Remote Seller's Licences opened under new numbers (a licence-type re-issue, not
churn); such events carry `is_reissue_wave = true`. The rule is a project heuristic (month plus category), not a
publisher fact. Gold also stores category per event so consumers can filter further.

## ADR-013: Gold review findings and fixes (2026-12-21)
`scripts/review_gold.py` audits gold. Keys, joins and intervals were clean (no null keys, no overlapping versions,
no identical adjacent hashes, snapshot fact = silver rows). The review found noise, which led to three changes:
1. Licensee identity now ignores legal-form suffix, `LIMITED`/`LTD`, `INC.` and registration ids such as
   `(A0008051E)`. Near-identical old/new licensee pairs (Jaro-Winkler >= 0.95) fell from 449 to 73. The cosmetic
   share of raw changes rose from 27.6% to 32.0% (32,816 raw vs 22,327 normalised), superseding ADR-011.
2. Trading-hours text equal to a category name ("Remote Seller's Licence" as hours) is now the same class as
   "Ordinary": 1,005 such placeholder fills in 2024-06 were not real hours changes.
3. New event columns: `is_transient` (the change reverts within 2 months: 1,917 licensee, 376 capacity, 102 hours,
   9 category events), `involves_null` (a value filled in or blanked: 3,272 of 4,996 capacity events, 2,550 of them
   in 2024-10) and `in_event_wave` (volume above 5x the median month and >= 200 events).
Open caveat, not fixable from this data: in 2026-04 the publisher's own data moved about 4,100 Restaurant and cafe
licences from "Ordinary" (code 99) to "Trading to 1am" (code 2), so licences flagged `trades_after_11pm` jump from
5,792 (2026-03) to 9,933 (2026-04), then to 11,558 by 2026-11. Whether this is a rule change or a recode is unknown.
Any analysis of late-night licences over time (P02 trend, P04 treatment, P06 labels) must treat 2026-04 as a break
and prefer `opened` events over level counts. The wave detector also lists 2022-07/08 (licensee changes 1,160 and
1,359, openings 1,533 in 2022-08), 2024-10 (3,135 capacity fills) and the July closure lapses.

## ADR-014: Correction to ADR-012 about July closures (2026-12-22)
ADR-012 and ADR-008 described the July closure spikes as "lapse and renewal", implying licences return. P02 measured
it: of the licences present in June and absent in July, only 1% (2023), 4% (2024) and 4% (2025) are back by November.
July closures are therefore mostly permanent exits (an annual clear-out, plausibly licences not renewed at financial-year
end; the publisher does not state a reason). Overall, 27% of closure events (3,034 of 11,375, any later reopening of the same number) are followed by a reopening, so the
`is_reopen` flag still matters, but July is not a "temporary lapse" and the dashboard and memo say so.
