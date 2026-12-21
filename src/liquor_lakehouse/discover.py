"""Discover monthly resources from the public DataVic dataset pages (HTML; /api/ is disallowed).

Politeness: 10 s between requests (the host's declared Crawl-Delay), identifiable User-Agent.
"""

from __future__ import annotations

import csv
import re
import time
import urllib.request
from datetime import datetime
from pathlib import Path

PAGES = (
    "https://discover.data.vic.gov.au/dataset/victorian-liquor-licences-by-location",
    "https://discover.data.vic.gov.au/dataset/victorian-liquor-licences-by-location/historical",
)
USER_AGENT = "p01-liquor-lakehouse/0.1 (open-data portfolio project)"
CRAWL_DELAY = 10.0
_ITEM = re.compile(
    r'<li class="resource-item" data-id="([^"]+)">(.*?)</li>'
    r'\s*(?=<li class="resource-item"|\s*</ul>)',
    re.S,
)
_LABEL = re.compile(r"resource-summary.*?<p>\s*([A-Za-z]+ \d{4})", re.S)
_URL = re.compile(r'href="(https://[^"]+\.(?:xlsx|xls|csv))"')
FIELDS = ["resource_id", "month_label", "snapshot_month", "url", "format"]


def month_of(label: str) -> str:
    """Parse 'October 2026' or 'Feb 2025' (the page labels are inconsistent)."""
    for fmt in ("%B %Y", "%b %Y"):
        try:
            return datetime.strptime(label, fmt).strftime("%Y-%m")
        except ValueError:
            continue
    raise ValueError(f"unparseable month label: {label!r}")


def parse_resources(html: str) -> list[dict]:
    rows = []
    for rid, body in _ITEM.findall(html):
        m, u = _LABEL.search(body), _URL.search(body)
        if m and u:
            rows.append(
                {
                    "resource_id": rid,
                    "month_label": m.group(1),
                    "snapshot_month": month_of(m.group(1)),
                    "url": u.group(1),
                    "format": u.group(1).rsplit(".", 1)[-1].lower(),
                }
            )
    return rows


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf8", "replace")


def discover(pages: tuple[str, ...] = PAGES) -> list[dict]:
    found: dict[str, dict] = {}
    for i, page in enumerate(pages):
        if i:
            time.sleep(CRAWL_DELAY)
        for r in parse_resources(fetch(page)):
            found[r["snapshot_month"]] = r
    return [found[m] for m in sorted(found)]


def write_manifest(rows: list[dict], path: Path) -> None:
    with path.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def read_manifest(path: Path) -> list[dict]:
    with path.open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def new_months(live: list[dict], known: list[dict]) -> list[dict]:
    have = {r["snapshot_month"] for r in known}
    return [r for r in live if r["snapshot_month"] not in have]


if __name__ == "__main__":
    live = discover()
    known = read_manifest(Path("manifest/sources.csv"))
    fresh = [r["snapshot_month"] for r in new_months(live, known)]
    print(f"{len(live)} months listed, new vs manifest: {fresh}")
