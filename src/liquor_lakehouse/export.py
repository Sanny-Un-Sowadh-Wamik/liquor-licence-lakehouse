"""Export dbt marts and a release bundle of gold Parquet + SCHEMA.md (the contract for P2/P4/P6)."""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import duckdb


def export_marts(db: Path, out_dir: Path) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db), read_only=True)
    names = [
        r[0]
        for r in con.sql(
            "select table_name from information_schema.tables where table_name like 'mart_%'"
        ).fetchall()
    ]
    for n in names:
        con.sql(f"copy {n} to '{out_dir}/{n}.parquet' (format parquet)")
    return sorted(names)


def bundle(gold_dir: Path, schema_md: Path, out_zip: Path) -> int:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(gold_dir.glob("*.parquet")) + sorted(
            (gold_dir / "marts").glob("*.parquet")
        ):
            z.write(p, p.relative_to(gold_dir))
        z.write(schema_md, "SCHEMA.md")
    return out_zip.stat().st_size


if __name__ == "__main__":
    data = Path("data")
    print(export_marts(data / "dbt_marts.duckdb", data / "gold" / "marts"))
    if len(sys.argv) > 1 and sys.argv[1] == "bundle":
        print(
            bundle(data / "gold", Path("docs/SCHEMA.md"), data / "release" / "licence_gold.zip"),
            "bytes",
        )
