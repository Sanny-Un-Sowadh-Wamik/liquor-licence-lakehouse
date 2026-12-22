"""Polite downloader for the monthly licence files listed in manifest/sources.csv.

Documented robots.txt exception for these files only (see DECISIONS.md ADR-001). One request at a time,
>= 2 s between requests, each file fetched once, SHA-256 recorded.
"""

from __future__ import annotations

import csv
import hashlib
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

USER_AGENT = "p01-liquor-lakehouse/0.1 (open-data portfolio project; contact via GitHub repo)"
DELAY_SECONDS = 2.0


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_all(manifest: Path, out_dir: Path, log: Path) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(manifest.open(encoding="utf8")))
    results: list[dict] = []
    for r in rows:
        month, url = r["snapshot_month"], r["url"]
        dest = out_dir / f"{month}.{r['format']}"
        status, err = "ok", ""
        if dest.exists():
            status = "cached"
        else:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    tmp = dest.with_suffix(dest.suffix + ".part")
                    tmp.write_bytes(resp.read())
                    tmp.rename(dest)
            except (urllib.error.URLError, TimeoutError) as e:  # recorded, not retried
                status, err = "failed", str(e)
            time.sleep(DELAY_SECONDS)
        results.append(
            {
                "snapshot_month": month,
                "url": url,
                "status": status,
                "error": err,
                "file": dest.name if dest.exists() else "",
                "bytes": dest.stat().st_size if dest.exists() else 0,
                "sha256": sha256_file(dest) if dest.exists() else "",
            }
        )
        print(month, status, err, flush=True)
    with log.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    return results


if __name__ == "__main__":
    download_all(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
