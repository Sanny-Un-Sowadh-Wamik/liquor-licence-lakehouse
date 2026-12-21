"""Local orchestrator: the same task graph as the Airflow DAG, runnable on a laptop.

monthly   -> discover new months, fetch them, ingest, then rebuild gold, dbt marts, checks, report
backfill  -> (re)ingest an inclusive month range from data/raw, then rebuild gold onward once
Each step is a function returning a small dict; failures stop the run and are logged to
data/orchestration_log.jsonl so a re-run resumes cheaply (bronze is idempotent by file hash).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from .checks import expected_months
from .pipeline import run_month

WAIVER_ENV = "P01_ALLOW_ROBOTS_DISALLOWED_FILES"


def _log(data: Path, record: dict) -> None:
    with (data / "orchestration_log.jsonl").open("a", encoding="utf8") as f:
        f.write(
            json.dumps({"ts": datetime.now(UTC).isoformat(timespec="seconds"), **record}) + "\n"
        )


def run_step(data: Path, name: str, fn: Callable[[], dict | None]) -> dict:
    t0 = time.perf_counter()
    try:
        out = fn() or {}
        rec = {"step": name, "status": "ok", "seconds": round(time.perf_counter() - t0, 2), **out}
    except Exception as e:
        rec = {
            "step": name,
            "status": "failed",
            "error": repr(e),
            "seconds": round(time.perf_counter() - t0, 2),
        }
        _log(data, rec)
        raise
    _log(data, rec)
    return rec


def _make(target: str) -> dict:
    subprocess.run(["make", target], check=True)
    return {"make": target}


def _const(value: dict) -> Callable[[], dict]:
    def go() -> dict:
        return value

    return go


def _skip() -> dict:
    return {"reason": "no raw file (missing at source)"}


def _ingest(month: str, data: Path) -> Callable[[], dict]:
    def go() -> dict:
        return {"rows": run_month(month, data)["silver"]["rows_silver"]}

    return go


def _make_fn(target: str) -> Callable[[], dict]:
    def go() -> dict:
        return _make(target)

    return go


def months_in_range(start: str, end: str) -> list[str]:
    return expected_months(start, end)


def backfill(start: str, end: str, data: Path = Path("data"), build: bool = True) -> list[dict]:
    steps = []
    raw = {p.stem for p in (data / "raw").iterdir()}
    for m in months_in_range(start, end):
        if m not in raw:
            steps.append(
                run_step(data, f"skip:{m}", lambda: {"reason": "no raw file (missing at source)"})
            )
            continue
        steps.append(run_step(data, f"ingest:{m}", _ingest(m, data)))
    if build:
        for target in ("gold", "dbt", "export-marts", "schema", "report"):
            steps.append(run_step(data, f"make:{target}", _make_fn(target)))
    return steps


def monthly(data: Path = Path("data")) -> list[dict]:
    """Discover, fetch and process months newer than the manifest (needs the waiver ack)."""
    from .discover import discover, new_months, read_manifest, write_manifest

    if os.environ.get(WAIVER_ENV) != "1":
        raise PermissionError(
            f"Set {WAIVER_ENV}=1 to confirm the owner's robots.txt waiver for the licence files "
            "(see DECISIONS.md ADR-001); refusing to download otherwise."
        )
    manifest = Path("manifest/sources.csv")
    known = read_manifest(manifest)
    live = discover()
    fresh = new_months(live, known)
    if not fresh:
        return [run_step(data, "discover", _const({"new_months": []}))]
    write_manifest(sorted(known + fresh, key=lambda r: r["snapshot_month"]), manifest)
    steps = [
        run_step(data, "discover", lambda: {"new_months": [r["snapshot_month"] for r in fresh]})
    ]
    steps.append(run_step(data, "make:fetch", lambda: _make("fetch")))
    last = max(r["snapshot_month"] for r in fresh)
    first = min(r["snapshot_month"] for r in fresh)
    steps += backfill(first, last, data)
    return steps


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("monthly")
    b = sub.add_parser("backfill")
    b.add_argument("--from", dest="start", required=True)
    b.add_argument("--to", dest="end", required=True)
    b.add_argument("--no-build", action="store_true")
    a = p.parse_args()
    steps = monthly() if a.cmd == "monthly" else backfill(a.start, a.end, build=not a.no_build)
    for s in steps:
        print(json.dumps(s))


if __name__ == "__main__":
    main()
