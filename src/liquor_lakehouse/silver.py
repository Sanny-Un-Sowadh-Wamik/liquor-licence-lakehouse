"""Silver layer: typed, standardised, one row per (licence_num, snapshot_month) + quarantine.

Hard rules (row is quarantined, not loaded): licence_num missing/non-numeric, duplicate
licence_num within the month (first kept), category missing.
Soft rules (field nulled and noted in `dq_flags`): postcode not 4 digits, lat/lon outside the
Victoria bounding box, capacity non-numeric or negative.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pandas as pd

from .bronze import verify_parquet
from .schema import CANONICAL, map_columns
from .standards import (
    AFTER_11PM_CODES,
    COUNCIL_RENAMES,
    LATE_TRADING_HOURS,
    SUBURB_PLACEHOLDERS,
    canonical_category,
    key,
)

VIC_LAT = (-39.3, -33.9)
VIC_LON = (140.9, 150.1)
SILVER_COLUMNS = (
    *CANONICAL,
    "council_raw",
    "trades_after_11pm",
    "after_11pm_source",
    "dq_flags",
    "_snapshot_month",
    "_source_file",
    "_file_sha256",
)
_WS = re.compile(r"\s+")


def _clean(s: pd.Series) -> pd.Series:
    out = s.astype("string").str.replace(_WS, " ", regex=True).str.strip()
    return out.mask(out == "")


def _add(flags: pd.Series, mask: pd.Series, name: str) -> pd.Series:
    mask = mask.fillna(False).astype(bool)
    return flags.where(~mask, flags + (name + ";"))  # type: ignore[operator]


def build_silver(bronze: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    raw_cols = [c for c in bronze.columns if not c.startswith("_")]
    mapping, unmapped, absent = map_columns(raw_cols)
    df = bronze.rename(columns=mapping)
    for c in absent:
        df[c] = pd.NA
    for c in CANONICAL:
        df[c] = _clean(df[c])

    flags = pd.Series("", index=df.index, dtype="string")
    reasons = pd.Series("", index=df.index, dtype="string")

    bad_num = df["licence_num"].isna() | ~df["licence_num"].fillna("").str.fullmatch(r"\d+")
    reasons = reasons.mask(bad_num, "invalid_licence_num")
    dup = df["licence_num"].duplicated(keep="first") & ~bad_num
    reasons = reasons.mask(dup & (reasons == ""), "duplicate_licence_num")
    reasons = reasons.mask(df["category"].isna() & (reasons == ""), "missing_category")

    # soft rules
    pc_bad = df["postcode"].notna() & ~df["postcode"].str.fullmatch(r"\d{4}")
    flags = _add(flags, pc_bad, "postcode_invalid")
    df["postcode"] = df["postcode"].mask(pc_bad)
    ppc_bad = df["postal_postcode"].notna() & ~df["postal_postcode"].str.fullmatch(r"\d{4}")
    df["postal_postcode"] = df["postal_postcode"].mask(ppc_bad)

    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")
    present = df["latitude"].notna() | df["longitude"].notna()
    outside = present & ~(lat.between(*VIC_LAT) & lon.between(*VIC_LON))
    flags = _add(flags, outside, "latlon_outside_vic")
    df["latitude"], df["longitude"] = lat.mask(outside), lon.mask(outside)

    cap = pd.to_numeric(df["max_capacity"], errors="coerce")
    cap_bad = df["max_capacity"].notna() & ~(cap >= 0)
    flags = _add(flags, cap_bad, "capacity_invalid")
    df["max_capacity"] = cap.mask(cap_bad).astype("Int64")

    # standardisation (values only; unknown categories are kept and flagged, never silently dropped)
    cat = df["category"].map(canonical_category, na_action="ignore")
    unknown_cat = df["category"].notna() & cat.isna()
    flags = _add(flags, unknown_cat, "category_unknown")
    df["category"] = cat.where(~unknown_cat, df["category"]).astype("string")

    df["suburb"] = df["suburb"].str.upper()
    placeholder = df["suburb"].isin(SUBURB_PLACEHOLDERS)
    flags = _add(flags, placeholder, "suburb_not_applicable")
    df["suburb"] = df["suburb"].mask(placeholder)

    df["council_raw"] = df["council"]
    df["council"] = df["council"].str.upper().replace(COUNCIL_RENAMES)

    # late-night flag: source code when present, else the trading-hours text (2026-06 onward)
    code_flag = df["after_11pm"].map(AFTER_11PM_CODES, na_action="ignore")
    unknown_code = df["after_11pm"].notna() & code_flag.isna()
    flags = _add(flags, unknown_code, "after_11pm_unknown_code")
    hours_flag = df["trading_hours"].map(lambda h: key(h) in LATE_TRADING_HOURS, na_action="ignore")
    df["trades_after_11pm"] = code_flag.where(df["after_11pm"].notna(), hours_flag).astype(
        "boolean"
    )
    df["after_11pm_source"] = (
        pd.Series(pd.NA, index=df.index, dtype="string")
        .mask(df["after_11pm"].notna(), "source_code")
        .mask(df["after_11pm"].isna() & df["trading_hours"].notna(), "derived_from_trading_hours")
    )

    df["gaming"] = df["gaming"].str.upper().map({"Y": True, "N": False}).astype("boolean")
    df["metro_regional"] = df["metro_regional"].str.title()
    df["dq_flags"] = flags.str.rstrip(";")

    quarantined = reasons != ""
    keep = df.loc[~quarantined, [*SILVER_COLUMNS]].reset_index(drop=True)
    quar = bronze.loc[quarantined].copy()
    quar["_quarantine_reason"] = reasons[quarantined]
    info = {
        "rows_in": len(bronze),
        "rows_silver": len(keep),
        "rows_quarantined": len(quar),
        "unmapped_columns": unmapped,
        "absent_columns": absent,
    }
    return keep, quar.reset_index(drop=True), info


def _replace(df: pd.DataFrame, part: Path) -> None:
    tmp = part.with_name(f".tmp_{part.name}")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    df.to_parquet(tmp / "data.parquet", index=False)
    verify_parquet(tmp / "data.parquet", len(df))
    shutil.rmtree(part, ignore_errors=True)
    tmp.rename(part)


def write_silver(month: str, bronze_dir: Path, silver_dir: Path, quarantine_dir: Path) -> dict:
    bronze = pd.read_parquet(bronze_dir / f"snapshot_month={month}" / "data.parquet")
    keep, quar, info = build_silver(bronze)
    _replace(keep, silver_dir / f"snapshot_month={month}")
    _replace(quar, quarantine_dir / f"snapshot_month={month}")
    return {"month": month, **info}
