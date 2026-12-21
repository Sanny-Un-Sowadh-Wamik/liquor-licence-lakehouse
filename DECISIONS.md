# Decisions

## ADR-001: Do not auto-download files that robots.txt disallows (2026-12-21)
The monthly licence files sit on hosts whose robots.txt disallows generic crawlers from the file paths
(www.vic.gov.au: `*.xls*`/`*.csv`; content.vic.gov.au: everything). The project rule is to respect robots.txt,
so no file bodies were downloaded. Pending owner decision: (a) owner downloads the files by hand in a browser
into `data/raw/`, (b) ask the publisher for bulk/permission, or (c) owner explicitly waives the rule.
Note: HEAD requests (headers only, no body) were sent to all 59 file URLs to read sizes/status before robots.txt
had been read; no further requests will be made to those paths.
