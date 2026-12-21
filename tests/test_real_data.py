"""Checks on the real downloaded history. Skipped when data/ is absent (e.g. in CI)."""

from pathlib import Path

import duckdb
import pytest

from liquor_lakehouse.checks import run_checks
from liquor_lakehouse.standards import AFTER_11PM_CODES, CATEGORIES, LATE_TRADING_HOURS

SILVER = Path("data/silver")
pytestmark = pytest.mark.skipif(
    not SILVER.exists() or len(list(SILVER.glob("*/data.parquet"))) < 50,
    reason="full silver history not built (run `make ingest-all`)",
)


@pytest.fixture(scope="module")
def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()
    c.sql(
        "create view s as select * from read_parquet('data/silver/*/data.parquet', "
        "hive_partitioning=true, union_by_name=true)"
    )
    return c


def test_checks_have_no_hard_failures():
    failed = [r for r in run_checks(SILVER, Path("data/bronze")) if r["status"] == "fail"]
    assert failed == []


def test_exactly_the_14_known_categories(con):
    cats = {r[0] for r in con.sql("select distinct category from s").fetchall()}
    assert cats == set(CATEGORIES)


def test_late_night_text_rule_reproduces_source_code_on_every_row(con):
    late = ", ".join(f"'{t}'" for t in sorted(LATE_TRADING_HOURS))
    codes = ", ".join(f"'{c}'" for c, v in AFTER_11PM_CODES.items() if v)
    n = con.sql(
        f"select count(*) from s where after_11pm is not null and "
        f"(after_11pm in ({codes})) <> (lower(trading_hours) in ({late}))"
    ).fetchone()
    assert n is not None and n[0] == 0


def test_every_row_after_2026_06_has_a_derived_flag_or_null_hours(con):
    n = con.sql(
        "select count(*) from s where trades_after_11pm is null and trading_hours is not null"
    ).fetchone()
    assert n is not None and n[0] == 0


def test_council_rename_does_not_split_a_council(con):
    n = con.sql("select count(*) from s where council = 'MORELAND CITY COUNCIL'").fetchone()
    assert n is not None and n[0] == 0
