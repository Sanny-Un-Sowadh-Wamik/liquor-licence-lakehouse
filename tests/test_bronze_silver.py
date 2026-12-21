from pathlib import Path

import pandas as pd

from liquor_lakehouse.bronze import ingest_month, read_raw
from liquor_lakehouse.silver import build_silver, write_silver
from tests.conftest import LAYOUT_2026, LAYOUT_OLD, old_row, write_xlsx


def test_header_found_at_either_offset_and_blank_columns_dropped(tmp_path: Path):
    p3 = write_xlsx(tmp_path / "a.xlsx", LAYOUT_OLD, [old_row("1")], "as of 31/01/2022", offset=3)
    p5 = write_xlsx(tmp_path / "b.xlsx", LAYOUT_OLD, [old_row("1")], "as of 31/01/2022", offset=5)
    for p in (p3, p5):
        df, title = read_raw(p)
        assert title == "2022-01"
        assert list(df.columns)[0] == "Licence Num"
        assert df.shape == (1, 19)


def test_bronze_keeps_leading_zeros_and_lineage(raw_old: Path, tmp_path: Path):
    res = ingest_month(raw_old, "2022-01", tmp_path / "bronze")
    assert res["status"] == "written" and res["rows"] == 3 and res["title_matches"]
    df = pd.read_parquet(tmp_path / "bronze/snapshot_month=2022-01/data.parquet")
    assert "00012345" in set(df["Licence Num"])
    assert df["_file_sha256"].nunique() == 1 and df["_snapshot_month"].iloc[0] == "2022-01"


def test_bronze_rerun_is_idempotent(raw_old: Path, tmp_path: Path):
    first = ingest_month(raw_old, "2022-01", tmp_path / "bronze")
    target = tmp_path / "bronze/snapshot_month=2022-01/data.parquet"
    mtime, before = target.stat().st_mtime_ns, pd.read_parquet(target)
    second = ingest_month(raw_old, "2022-01", tmp_path / "bronze")
    assert (first["status"], second["status"]) == ("written", "skipped")
    assert target.stat().st_mtime_ns == mtime
    pd.testing.assert_frame_equal(before, pd.read_parquet(target))
    assert len(list((tmp_path / "bronze").iterdir())) == 1  # no stray tmp dirs


def test_silver_normalises_and_types(raw_old: Path, tmp_path: Path):
    ingest_month(raw_old, "2022-01", tmp_path / "bronze")
    write_silver("2022-01", tmp_path / "bronze", tmp_path / "silver", tmp_path / "q")
    s = pd.read_parquet(tmp_path / "silver/snapshot_month=2022-01/data.parquet")
    assert s["licence_num"].is_unique and "00012345" in set(s["licence_num"])
    assert set(s["suburb"]) == {"BRUNSWICK", "FITZROY"}  # "  Fitzroy  " trimmed and upper-cased
    assert str(s["max_capacity"].dtype) == "Int64" and s["gaming"].eq(False).all()


def test_silver_quarantines_hard_failures_and_nulls_soft_ones():
    cols = [c for c in LAYOUT_OLD if c]
    rows = [
        old_row("1"),
        old_row("1", Suburb="DUP"),
        old_row("abc"),
        old_row("4", Category=""),
        old_row("5", Postcode="0", Latitude="10.0", **{"Maximum Capacity": "-3"}),
    ]
    bronze = pd.DataFrame(
        [[v for v, h in zip(r, LAYOUT_OLD, strict=True) if h] for r in rows],
        columns=cols,
        dtype="string",
    )
    bronze["_snapshot_month"] = "2022-01"
    bronze["_source_file"] = "x"
    bronze["_file_sha256"] = "y"
    silver, quar, info = build_silver(bronze)
    assert sorted(quar["_quarantine_reason"]) == [
        "duplicate_licence_num",
        "invalid_licence_num",
        "missing_category",
    ]
    assert info["rows_silver"] == 2
    bad = silver.set_index("licence_num").loc["5"]
    assert pd.isna(bad["postcode"]) and pd.isna(bad["latitude"]) and pd.isna(bad["max_capacity"])
    assert set(bad["dq_flags"].split(";")) == {
        "postcode_invalid",
        "latlon_outside_vic",
        "capacity_invalid",
    }


def test_2026_layout_gets_null_columns_not_errors(tmp_path: Path):
    row: list[str | None] = [
        "31100138",
        "X",
        "Y",
        "BYO Permit",
        "BYO Permit",
        "",
        "1 A St",
        None,
        None,
        "FALLS CREEK",
        "3699",
        "ALPINE",
        "Hume",
        None,
        None,
        "Regional",
        "-36.86",
        "147.27",
        "PO BOX",
        "CANTERBURY",
        "3126",
    ]
    p = write_xlsx(tmp_path / "2026-06.xlsx", LAYOUT_2026, [row], "as of 30/06/2026", offset=4)
    ingest_month(p, "2026-06", tmp_path / "bronze")
    r = write_silver("2026-06", tmp_path / "bronze", tmp_path / "silver", tmp_path / "q")
    assert r["absent_columns"] == ["after_11pm", "gaming"] and r["rows_silver"] == 1
