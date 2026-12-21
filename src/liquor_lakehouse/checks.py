"""Silver-layer data-quality checks. Status: pass | alert (review, never fails the run) | fail."""

from __future__ import annotations

from pathlib import Path

import duckdb

from .standards import CATEGORIES

START_MONTH = "2022-01"
MOM_TOLERANCE = 0.03  # alert if month-over-month row count moves by more than 3%


def expected_months(start: str, end: str) -> list[str]:
    y, m = int(start[:4]), int(start[5:])
    out: list[str] = []
    while f"{y}-{m:02d}" <= end:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _result(rule: str, status: str, detail: str, **extra: object) -> dict:
    return {"rule": rule, "status": status, "detail": detail, **extra}


def run_checks(silver_dir: Path, bronze_dir: Path | None = None) -> list[dict]:
    con = duckdb.connect()
    glob = str(silver_dir / "*" / "data.parquet")
    con.sql(
        f"create view s as select * from read_parquet('{glob}', hive_partitioning=true, "
        "union_by_name=true)"
    )
    out: list[dict] = []

    counts = dict(con.sql("select snapshot_month, count(*) from s group by 1").fetchall())
    present = sorted(counts)
    exp = expected_months(START_MONTH, present[-1])
    missing = [m for m in exp if m not in counts]
    out.append(
        _result(
            "no_snapshot_month_missing",
            "alert" if missing else "pass",
            f"{len(missing)} missing of {len(exp)} expected: {missing}",
            missing=missing,
        )
    )

    dup = con.sql(
        "select count(*) from (select licence_num, snapshot_month from s "
        "group by 1,2 having count(*)>1)"
    ).fetchone()
    out.append(
        _result(
            "unique_licence_month",
            "fail" if dup and dup[0] else "pass",
            f"{dup[0] if dup else 0} duplicated (licence_num, snapshot_month) keys",
        )
    )

    jumps = []
    for prev, cur in zip(present, present[1:], strict=False):
        if cur != expected_months(prev, cur)[1]:
            continue  # not consecutive months (gap): change spans several months, skip
        change = counts[cur] / counts[prev] - 1
        if abs(change) > MOM_TOLERANCE:
            jumps.append({"month": cur, "change": round(change, 4)})
    out.append(
        _result(
            "row_count_mom_within_tolerance",
            "alert" if jumps else "pass",
            f"{len(jumps)} months move more than {MOM_TOLERANCE:.0%}",
            months=jumps,
        )
    )

    allowed = ", ".join("'" + c.replace("'", "''") + "'" for c in CATEGORIES)
    bad_cat = con.sql(f"select count(*) from s where category not in ({allowed})").fetchone()
    out.append(
        _result(
            "category_in_allowed_list",
            "alert" if bad_cat and bad_cat[0] else "pass",
            f"{bad_cat[0] if bad_cat else 0} rows outside the 14 known categories",
        )
    )

    flags = dict(
        con.sql(
            "select f, count(*) from (select unnest(string_split(dq_flags, ';')) f from s "
            "where dq_flags <> '') group by 1"
        ).fetchall()
    )
    out.append(
        _result(
            "soft_rule_flags",
            "alert" if flags else "pass",
            f"rows nulled/flagged by soft rules: {flags}",
            flags=flags,
        )
    )

    pc = con.sql(
        "select count(*) from s where postcode is not null "
        "and not regexp_full_match(postcode, '\\d{4}')"
    ).fetchone()
    out.append(
        _result(
            "postcode_4_digits_or_null",
            "fail" if pc and pc[0] else "pass",
            f"{pc[0] if pc else 0} malformed postcodes in silver",
        )
    )

    if bronze_dir is not None:
        bglob = str(bronze_dir / "*" / "data.parquet")
        mism = con.sql(
            f"select _snapshot_month, _title_month from read_parquet('{bglob}', "
            "union_by_name=true) where _title_month is not null "
            "and _title_month <> _snapshot_month "
            "group by 1,2"
        ).fetchall()
        out.append(
            _result(
                "file_title_matches_snapshot_month",
                "alert" if mism else "pass",
                f"{len(mism)} files whose in-file title date differs from the DataVic "
                f"month label: {mism}",
            )
        )
    return out


def gold_checks(gold_dir: Path) -> list[dict]:
    """Checks on gold: event-volume waves a consumer must not mistake for real churn."""
    con = duckdb.connect()
    con.sql(f"create view e as select * from '{gold_dir}/fact_licence_event.parquet'")
    waves = con.sql(
        "select strftime(event_month,'%Y-%m') m, event_type, count(*) n from e "
        "where in_event_wave and not left_censored group by 1,2 order by 1,2"
    ).fetchall()
    return [
        _result(
            "event_volume_waves",
            "alert" if waves else "pass",
            f"{len(waves)} (month, event type) pairs far above their median volume",
            waves=[{"month": m, "event_type": t, "events": n} for m, t, n in waves],
        )
    ]


if __name__ == "__main__":
    import json

    results = run_checks(Path("data/silver"), Path("data/bronze"))
    if Path("data/gold/fact_licence_event.parquet").exists():
        results += gold_checks(Path("data/gold"))
    for r in results:
        print(f"[{r['status'].upper():5}] {r['rule']}: {r['detail']}")
        if r["rule"] == "row_count_mom_within_tolerance":
            print("        ", json.dumps(r["months"]))
        if r["rule"] == "event_volume_waves":
            print(
                "        ",
                "; ".join(f"{w['month']} {w['event_type']} {w['events']}" for w in r["waves"]),
            )
