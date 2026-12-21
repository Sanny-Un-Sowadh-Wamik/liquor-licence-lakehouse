"""One-off helper: build the source manifest from saved DataVic dataset pages.

Reads the HTML of the dataset landing page and its /historical tab (fetched
politely, honouring robots.txt crawl-delay) and writes a CSV of
resource_id, month_label, snapshot_month, url, format.
"""

from __future__ import annotations

import csv
import re
import sys
from datetime import datetime
from pathlib import Path

ITEM = re.compile(
    r'<li class="resource-item" data-id="([^"]+)">(.*?)</li>\s*(?=<li class="resource-item"|\s*</ul>)',
    re.S,
)
LABEL = re.compile(r"resource-summary.*?<p>\s*([A-Za-z]+ \d{4})", re.S)
URL = re.compile(r'href="(https://[^"]+\.(?:xlsx|xls|csv))"')


def _month(label: str) -> str:
    """Parse 'October 2026' or 'Feb 2025' (page labels are inconsistent)."""
    for fmt in ("%B %Y", "%b %Y"):
        try:
            return datetime.strptime(label, fmt).strftime("%Y-%m")
        except ValueError:
            continue
    raise ValueError(f"unparseable month label: {label!r}")


def parse(html: str) -> list[dict]:
    rows = []
    for rid, body in ITEM.findall(html):
        m, u = LABEL.search(body), URL.search(body)
        if not (m and u):
            continue
        month = _month(m.group(1))
        rows.append(
            {
                "resource_id": rid,
                "month_label": m.group(1),
                "snapshot_month": month,
                "url": u.group(1),
                "format": u.group(1).rsplit(".", 1)[-1].lower(),
            }
        )
    return rows


def main(paths: list[str], out: str) -> None:
    rows: dict[str, dict] = {}
    for p in paths:
        for r in parse(Path(p).read_text(encoding="utf8")):
            rows[r["resource_id"]] = r
    ordered = sorted(rows.values(), key=lambda r: r["snapshot_month"])
    with open(out, "w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(ordered[0]))
        w.writeheader()
        w.writerows(ordered)
    print(f"{len(ordered)} resources -> {out}")


if __name__ == "__main__":
    main(sys.argv[1:-1], sys.argv[-1])
