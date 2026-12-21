"""CLI: `python -m liquor_lakehouse.pipeline ingest --month 2022-01` (raw -> bronze -> silver)."""

from __future__ import annotations

import argparse
import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .bronze import ingest_month
from .gold import write_gold
from .silver import write_silver

DATA = Path("data")


def run_month(month: str, data: Path = DATA) -> dict:
    candidates = sorted((data / "raw").glob(f"{month}.*"))
    if not candidates:
        raise FileNotFoundError(f"no raw file for {month} in {data / 'raw'}")
    b = ingest_month(candidates[0], month, data / "bronze")
    s = write_silver(month, data / "bronze", data / "silver", data / "quarantine")
    return {"bronze": b, "silver": s}


def raw_months(data: Path = DATA) -> list[str]:
    return sorted(p.stem for p in (data / "raw").iterdir() if re.fullmatch(r"\d{4}-\d{2}", p.stem))


def run_all(data: Path = DATA, workers: int = 4) -> list[dict]:
    months = raw_months(data)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(run_month, months, [data] * len(months)))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["ingest", "ingest-all", "gold"])
    p.add_argument("--month", help="YYYY-MM (ingest only)")
    p.add_argument("--data", default=str(DATA))
    a = p.parse_args()
    if a.command == "gold":
        data = Path(a.data)
        print(json.dumps(write_gold(data / "silver", data / "gold"), indent=2))
    elif a.command == "ingest":
        print(json.dumps(run_month(a.month, Path(a.data)), indent=2, default=str))
    else:
        for r in run_all(Path(a.data)):
            b, s = r["bronze"], r["silver"]
            print(
                b["month"],
                b["status"],
                b["rows"],
                "quarantined",
                s["rows_quarantined"],
                "absent",
                s["absent_columns"],
                flush=True,
            )


if __name__ == "__main__":
    main()
