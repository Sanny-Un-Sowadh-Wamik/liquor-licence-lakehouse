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


GOLD = Path("data/gold")
gold_only = pytest.mark.skipif(not (GOLD / "dim_licence.parquet").exists(), reason="gold not built")


@pytest.fixture(scope="module")
def g() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()
    for t in ("dim_licence", "fact_licence_event", "fact_licence_snapshot", "dim_date"):
        c.sql(f"create view {t} as select * from '{GOLD}/{t}.parquet'")
    c.sql(
        "create view s as select * from read_parquet('data/silver/*/data.parquet', "
        "hive_partitioning=true, union_by_name=true)"
    )
    return c


def one(c: duckdb.DuckDBPyConnection, sql: str) -> int:
    r = c.sql(sql).fetchone()
    assert r is not None
    return int(r[0])


@gold_only
def test_snapshot_fact_has_exactly_the_silver_rows_and_every_row_has_a_version(g):
    assert one(g, "select count(*) from fact_licence_snapshot") == one(g, "select count(*) from s")
    assert one(g, "select count(*) from fact_licence_snapshot where licence_key is null") == 0


@gold_only
def test_versions_never_overlap_and_current_matches_latest_snapshot(g):
    overlaps = one(
        g,
        """select count(*) from (select valid_from,
        lag(last_seen_month) over (partition by licence_num order by version_no) pe
        from dim_licence) where pe is not null and valid_from <= pe""",
    )
    assert overlaps == 0
    latest = one(
        g,
        "select count(*) from fact_licence_snapshot where snapshot_month = "
        "(select max(snapshot_month) from dim_date)",
    )
    assert one(g, "select count(distinct licence_num) from dim_licence where is_current") == latest


@gold_only
def test_each_licence_opens_once_more_than_it_closes_only_if_it_is_current(g):
    bad = one(
        g,
        """with d as (select licence_num, sum((event_type='opened')::int)
                                  - sum((event_type='closed')::int) d
                              from fact_licence_event group by 1),
                    cur as (select licence_num, bool_or(is_current) c from dim_licence group by 1)
                    select count(*) from d join cur using (licence_num) where (d.d = 1) <> cur.c""",
    )
    assert bad == 0


@gold_only
def test_left_censored_openings_equal_the_first_snapshot_cohort(g):
    cohort = one(g, "select count(*) from s where snapshot_month = '2022-01'")
    flagged = one(
        g, "select count(*) from fact_licence_event where event_type = 'opened' and left_censored"
    )
    assert flagged == cohort


@gold_only
def test_layout_switch_month_does_not_create_a_wave_of_versions(g):
    n = one(
        g, "select count(*) from dim_licence where valid_from = '2026-06-01' and version_no > 1"
    )
    total = one(g, "select count(*) from fact_licence_snapshot where snapshot_month = '2026-06-01'")
    assert n < 0.02 * total  # a 23k-licence layout change must not look like 23k edits


@gold_only
def test_change_hash_ignores_cosmetic_edits_so_normalised_changes_are_fewer_than_raw():
    from liquor_lakehouse.gold import load_silver, build_tables  # noqa: I001

    t = build_tables(load_silver(SILVER))["_change_audit"].iloc[0]
    assert t["normalised_changes"] < t["raw_changes"]
