"""CLI: `python -m liquor_lakehouse.pipeline ingest --month 2022-01` (raw -> bronze -> silver)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .bronze import ingest_month
from .silver import write_silver

DATA = Path("data")


def run_month(month: str, data: Path = DATA) -> dict:
    candidates = sorted((data / "raw").glob(f"{month}.*"))
    if not candidates:
        raise FileNotFoundError(f"no raw file for {month} in {data / 'raw'}")
    b = ingest_month(candidates[0], month, data / "bronze")
    s = write_silver(month, data / "bronze", data / "silver", data / "quarantine")
    return {"bronze": b, "silver": s}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["ingest"])
    p.add_argument("--month", required=True, help="YYYY-MM")
    p.add_argument("--data", default=str(DATA))
    a = p.parse_args()
    print(json.dumps(run_month(a.month, Path(a.data)), indent=2, default=str))


if __name__ == "__main__":
    main()
