"""Data-quality report (markdown) and results.json, both produced from a run's real outputs."""

from __future__ import annotations

import json
import os
import platform
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from .checks import gold_checks, run_checks

DBT_RESULTS = (
    Path(os.environ.get("DBT_TARGET_PATH", Path.home() / ".cache/p01-dbt/target"))
    / "run_results.json"
)


def _dbt_summary() -> dict:
    if not DBT_RESULTS.exists():
        return {"available": False}
    res = json.loads(DBT_RESULTS.read_text())["results"]
    out: dict = {
        "available": True,
        "total": len(res),
        "pass": 0,
        "fail": 0,
        "tests": 0,
        "models": 0,
    }
    for r in res:
        kind = "tests" if r["unique_id"].startswith("test.") else "models"
        out[kind] += 1
        ok = r["status"] in ("pass", "success")
        out["pass" if ok else "fail"] += 1
    return out


def collect(data: Path) -> dict:
    con = duckdb.connect()
    silver = (
        f"read_parquet('{data}/silver/*/data.parquet', hive_partitioning=true, union_by_name=true)"
    )
    bronze = f"read_parquet('{data}/bronze/*/data.parquet', union_by_name=true)"
    quar = f"read_parquet('{data}/quarantine/*/data.parquet', union_by_name=true)"
    one = lambda q: (con.sql(q).fetchone() or [0])[0]  # noqa: E731
    g = data / "gold"
    ev = {
        k: v
        for k, v in con.sql(
            f"select event_type, count(*) from '{g}/fact_licence_event.parquet' group by 1"
        ).fetchall()
    }
    res = {
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "platform": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
        "months": one(f"select count(distinct snapshot_month) from {silver}"),
        "first_month": one(f"select min(snapshot_month) from {silver}"),
        "last_month": one(f"select max(snapshot_month) from {silver}"),
        "bronze_rows": one(f"select count(*) from {bronze}"),
        "silver_rows": one(f"select count(*) from {silver}"),
        "quarantine_rows": one(f"select count(*) from {quar}"),
        "licences": one(f"select count(distinct licence_num) from {silver}"),
        "versions": one(f"select count(*) from '{g}/dim_licence.parquet'"),
        "current_licences": one(f"select count(*) from '{g}/dim_licence.parquet' where is_current"),
        "events": ev,
        "events_total": sum(ev.values()),
        "waves": one(
            "select count(*) from (select event_type, event_month "
            f"from '{g}/fact_licence_event.parquet' "
            "where in_event_wave and not left_censored group by 1, 2)"
        ),
        "dbt": _dbt_summary(),
        "change_audit": json.loads((g / "_audit.json").read_text()),
    }
    return res


def render(data: Path, out_md: Path, out_json: Path) -> dict:
    silver_checks = run_checks(data / "silver", data / "bronze")
    gold = gold_checks(data / "gold")
    res = collect(data)
    out_json.write_text(json.dumps(res, indent=2, default=str))
    lines = [
        "# Data-quality report",
        "",
        f"Generated {res['generated_utc']} UTC on {res['platform']} by `make report`.",
        "",
        "## Row counts by layer",
        "",
        "| layer | rows |",
        "|---|---|",
        f"| bronze | {res['bronze_rows']:,} |",
        f"| silver | {res['silver_rows']:,} |",
        f"| quarantine | {res['quarantine_rows']:,} |",
        f"| gold versions (dim_licence) | {res['versions']:,} |",
        f"| gold events | {res['events_total']:,} |",
        "",
        f"{res['months']} snapshot months ({res['first_month']} to {res['last_month']}), "
        f"{res['licences']:,} distinct licences, {res['current_licences']:,} current.",
        "",
        "## Rule results",
        "",
        "| status | rule | detail |",
        "|---|---|---|",
    ]
    for r in silver_checks + gold:
        detail = str(r["detail"]).replace("|", "/")
        lines.append(f"| {r['status'].upper()} | `{r['rule']}` | {detail} |")
    d = res["dbt"]
    lines += ["", "## dbt build", ""]
    lines.append(
        f"{d['models']} models and {d['tests']} tests run: {d['pass']} passed, {d['fail']} failed."
        if d.get("available")
        else "No dbt run results found (run `make dbt`)."
    )
    waves = next((r for r in gold if r["rule"] == "event_volume_waves"), None)
    if waves and waves.get("waves"):
        lines += [
            "",
            "## Event-volume waves (flagged `in_event_wave`; treat with care in churn analysis)",
            "",
            "| month | event type | events |",
            "|---|---|---|",
        ]
        lines += [f"| {w['month']} | {w['event_type']} | {w['events']:,} |" for w in waves["waves"]]
    lines += [
        "",
        "Status meanings: PASS = rule holds; ALERT = review, run continues; FAIL = run is invalid.",
        "",
    ]
    out_md.write_text("\n".join(lines))
    return res


if __name__ == "__main__":
    base = Path("data")
    render(base, Path("docs/dq_report.md"), Path("docs/results.json"))
    print("wrote docs/dq_report.md and docs/results.json")
