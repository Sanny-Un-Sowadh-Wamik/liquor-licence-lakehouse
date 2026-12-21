"""Small pseudonymised sample of silver for CI and demos.

`make` keeps about 1 in 80 licences (by licence number) from the real silver layer and replaces
names and addresses with stable hashes. The register is public CC BY 4.0 data, but personal names
of sole traders do not belong in a public repo. `load` rebuilds a silver directory from the file.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import duckdb
import pandas as pd

SAMPLE = Path("sample/silver_sample.parquet")
TEXT_COLS = ("licensee", "trading_as", "address", "postal_address", "postal_suburb")


def _h(prefix: str, v: str | None) -> str | None:
    return None if v is None else f"{prefix}-{hashlib.sha256(v.encode()).hexdigest()[:8].upper()}"


def make_sample(silver_dir: Path, out: Path = SAMPLE, modulus: int = 80) -> int:
    df = duckdb.sql(
        f"select * from read_parquet('{silver_dir}/*/data.parquet', hive_partitioning=true, "
        f"union_by_name=true) where cast(licence_num as bigint) % {modulus} = 0"
    ).df()
    for c in TEXT_COLS:
        prefix = c[:3].upper()
        df[c] = [None if pd.isna(v) else _h(prefix, v) for v in df[c]]
    df["postal_postcode"] = None
    df["latitude"] = df["latitude"].round(3)  # ~100 m: enough for geography, not a street address
    df["longitude"] = df["longitude"].round(3)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    return len(df)


def load_sample(out_dir: Path, sample: Path = SAMPLE) -> int:
    df = pd.read_parquet(sample)
    for month, g in df.groupby("snapshot_month"):
        d = out_dir / f"snapshot_month={month}"
        d.mkdir(parents=True, exist_ok=True)
        g.drop(columns=["snapshot_month"]).to_parquet(d / "data.parquet", index=False)
    return len(df)


if __name__ == "__main__":
    if sys.argv[1] == "make":
        print(make_sample(Path("data/silver")), "rows")
    else:
        print(load_sample(Path(sys.argv[2])), "rows")
