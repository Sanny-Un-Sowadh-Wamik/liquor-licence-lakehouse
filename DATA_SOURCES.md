# Data sources

## Victorian liquor licences by location (Liquor Control Victoria)
- Landing: https://discover.data.vic.gov.au/dataset/victorian-liquor-licences-by-location (current month)
- Historical tab: https://discover.data.vic.gov.au/dataset/victorian-liquor-licences-by-location/historical
- Licence: Creative Commons Attribution 4.0 International (stated on the dataset page, checked 2026-12-21)
- Retrieved (listing pages only): 2026-12-21
- Coverage found: 59 monthly resources, 2022-01 .. 2026-11, no missing months, no duplicate months
  (58 xlsx, 1 csv). Listing in `manifest/sources.csv` (built by `scripts/build_manifest_from_html.py`).
- Files are hosted on `www.vic.gov.au` and `content.vic.gov.au`, NOT on data.vic.gov.au (see below).

### Access constraints (checked 2026-12-21)
- `discover.data.vic.gov.au/robots.txt`: `Disallow: /api/` and `Crawl-Delay: 10`. The CKAN API named in the
  brief is therefore NOT used; month URLs were read from the public HTML dataset pages, 10 s between requests.
- `www.vic.gov.au/robots.txt` (User-agent *): `Disallow: /sites/default/files/*.xls` and `*.csv`
  (prefix match also covers `.xlsx`). Crawl-delay 2.
- `content.vic.gov.au/robots.txt` (User-agent *): `Disallow: /`.
- Result: automated download of the monthly files is disallowed for generic crawlers. Status: see DECISIONS.md ADR-001.
- Link rot: 3 of 59 file URLs returned HTTP 404 on a HEAD request (2022-05, 2024-05, 2025-03). Not yet re-checked.

### Download result (2026-12-21, under the robots.txt exception in DECISIONS.md ADR-001)
- 56 of 59 files downloaded; SHA-256 and sizes in `manifest/downloads.csv`.
- 3 months are NOT available: the publisher's own links return HTTP 404 (also re-checked on each month's
  DataVic resource page, which lists the same dead URL): **2022-05, 2024-05, 2025-03**.
  The pipeline treats these as missing snapshot months (data-quality alert, not a crash). Options: ask the
  publisher, or find the files by hand. No URLs were guessed.
- Four source layouts observed (header row offset and column names change; blank spacer columns):
  1. 2022-01..2024-01 (23 files): header on row 4, 'Licence Num'... 'Gaming'.
  2. 2022-03 (1 file, csv): `LicenceNum`, `LicenseeName`, `HoursAfter11pm`, `EGMVenue`, ... header row 1.
  3. 2024-02..2026-05 (26 files): header on row 5, extra blank columns after Address.
  4. 2026-06..2026-11 (6 files): **no `After 11 pm` and no `Gaming` columns**; `Patron Capacity (if applicable)`.

### Results of ingesting all 56 months (2026-12-21)
- 1,332,379 silver rows, 32,668 distinct licence numbers, 56 snapshot months, 0 quarantined rows, 0 duplicate
  (licence_num, snapshot_month) keys. Full run (bronze + silver, 4 workers): 82 s.
- Missing months (publisher links dead): 2022-05, 2024-05, 2025-03.
- Soft-rule rows: postcode `0`/malformed nulled in 18,449 rows, lat/lon outside Victoria in 18 rows,
  suburb "[Not applicable] -" in 17,476 rows.

### Gold build results (2026-12-21, after the gold review, `make gold`, about 14 s)
- fact_licence_snapshot 1,332,379 rows (= silver); dim_licence 57,110 versions for 32,668 licences
  (23,408 current); fact_licence_event 67,105 rows; dim_suburb 2,031; dim_category 14; dim_date 59.
- Events: 34,783 opened (25,177 left-censored Jan-2022 cohort, 2,115 reopenings, 7,491 genuinely new),
  11,375 closed, 9,512 changed_licensee, 6,342 changed_hours, 4,996 changed_capacity, 97 changed_category.
- Licences per spell count: 30,593 with one spell, 2,035 with two, 40 with three.
