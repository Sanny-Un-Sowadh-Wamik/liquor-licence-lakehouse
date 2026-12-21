from pathlib import Path

import pandas as pd

from liquor_lakehouse.checks import expected_months, run_checks


def _part(root: Path, month: str, n: int, category: str = "General Licence") -> None:
    d = root / f"snapshot_month={month}"
    d.mkdir(parents=True)
    pd.DataFrame(
        {
            "licence_num": [str(i) for i in range(n)],
            "category": category,
            "postcode": "3000",
            "dq_flags": "",
        }
    ).to_parquet(d / "data.parquet", index=False)


def test_expected_months_spans_year_boundary():
    assert expected_months("2022-11", "2023-02") == ["2022-11", "2022-12", "2023-01", "2023-02"]


def test_missing_month_and_big_jump_are_alerts_not_failures(tmp_path: Path):
    _part(tmp_path, "2022-01", 100)
    _part(tmp_path, "2022-03", 100)  # 2022-02 missing
    _part(tmp_path, "2022-04", 90)  # -10%
    res = {r["rule"]: r for r in run_checks(tmp_path)}
    assert res["no_snapshot_month_missing"]["status"] == "alert"
    assert res["no_snapshot_month_missing"]["missing"] == ["2022-02"]
    assert res["row_count_mom_within_tolerance"]["months"] == [{"month": "2022-04", "change": -0.1}]
    assert res["unique_licence_month"]["status"] == "pass"


def test_gap_does_not_count_as_a_mom_jump(tmp_path: Path):
    _part(tmp_path, "2022-01", 100)
    _part(tmp_path, "2022-03", 80)  # -20% but spans a gap
    res = {r["rule"]: r for r in run_checks(tmp_path)}
    assert res["row_count_mom_within_tolerance"]["status"] == "pass"


def test_unknown_category_alerts(tmp_path: Path):
    _part(tmp_path, "2022-01", 10, category="Mystery Licence")
    res = {r["rule"]: r for r in run_checks(tmp_path)}
    assert res["category_in_allowed_list"]["status"] == "alert"
