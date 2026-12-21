"""Bronze layer: raw monthly file -> parquet, values kept as strings, plus lineage columns."""

from __future__ import annotations

import csv
import hashlib
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

import openpyxl
import pandas as pd
import pyarrow.parquet as pq

HEADER_RE = re.compile(r"^\s*licen[cs]e\s*(num|number)\b", re.I)
TITLE_RE = re.compile(r"as of\s+(\d{1,2})/(\d{1,2})/(\d{4})", re.I)
META_COLS = ("_source_file", "_snapshot_month", "_ingested_at", "_file_sha256", "_title_month")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_parquet(path: Path, expected_rows: int) -> None:
    """Fail loudly if a freshly written file is truncated or has the wrong row count."""
    n = pq.ParquetFile(path).metadata.num_rows
    if n != expected_rows:
        raise OSError(f"{path}: wrote {expected_rows} rows but file holds {n}")


def _cell(v: object) -> str | None:
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _read_rows(path: Path) -> list[list[str | None]]:
    if path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8-sig", errors="replace") as f:
            return [[c if c != "" else None for c in row] for row in csv.reader(f)]
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb[wb.sheetnames[0]]
        return [[_cell(c) for c in row] for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def read_raw(path: Path) -> tuple[pd.DataFrame, str | None]:
    """Locate the header row (offset varies by layout), drop empty unnamed columns.

    Returns (all-string DataFrame with the source's own column names, title month or None).
    """
    rows = _read_rows(path)
    title_month = None
    header_idx = None
    for i, row in enumerate(rows[:15]):
        text = " ".join(c for c in row if c)
        m = TITLE_RE.search(text)
        if m and title_month is None:
            title_month = f"{m.group(3)}-{int(m.group(2)):02d}"
        if row and row[0] and HEADER_RE.match(row[0]):
            header_idx = i
            break
    if header_idx is None:
        raise ValueError(f"{path.name}: no header row starting with 'Licence Num' in first 15 rows")
    header = rows[header_idx]
    body = [r for r in rows[header_idx + 1 :] if any(c is not None and c.strip() for c in r if c)]
    width = len(header)
    df = pd.DataFrame(
        [(r + [None] * width)[:width] for r in body], columns=range(width), dtype=object
    )
    keep = [i for i, h in enumerate(header) if h and h.strip()]
    df = df[keep]
    df.columns = pd.Index([str(header[i]).strip() for i in keep])
    if df.columns.duplicated().any():
        dup = df.columns[df.columns.duplicated()].tolist()
        raise ValueError(f"{path.name}: duplicate header names {dup}")
    return df, title_month


def ingest_month(raw_path: Path, month: str, bronze_dir: Path) -> dict:
    """Idempotent: if the partition already holds this file's SHA-256 it is left untouched."""
    sha = sha256_file(raw_path)
    part = bronze_dir / f"snapshot_month={month}"
    target = part / "data.parquet"
    if target.exists():
        try:  # an unreadable partition (e.g. interrupted write) is rebuilt, not trusted
            existing = pd.read_parquet(target, columns=["_file_sha256"])
        except Exception:
            existing = None
        if existing is not None and len(existing) and existing["_file_sha256"].iloc[0] == sha:
            return {"month": month, "status": "skipped", "rows": len(existing), "sha256": sha}
    df, title_month = read_raw(raw_path)
    df = df.astype("string")
    df["_source_file"] = raw_path.name
    df["_snapshot_month"] = month
    df["_ingested_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    df["_file_sha256"] = sha
    df["_title_month"] = title_month
    tmp = bronze_dir / f".tmp_{month}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    df.to_parquet(tmp / "data.parquet", index=False)
    shutil.rmtree(part, ignore_errors=True)
    tmp.rename(part)
    return {
        "month": month,
        "status": "written",
        "rows": len(df),
        "sha256": sha,
        "title_month": title_month,
        "title_matches": title_month in (None, month),
    }
