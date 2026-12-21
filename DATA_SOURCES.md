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
