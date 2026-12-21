"""Benchmark the full pipeline from raw files in a scratch directory (cold: no bronze/silver/gold).

Run: uv run python scripts/benchmark.py   -> writes docs/benchmark.json
Raw files are symlinked from data/raw; derived layers are written to a temporary directory.
"""

import json
import os
import platform
import resource
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from liquor_lakehouse.checks import gold_checks, run_checks
from liquor_lakehouse.gold import write_gold
from liquor_lakehouse.pipeline import run_all


def main() -> None:
    raw_src = Path("data/raw").resolve()
    tmp = Path(tempfile.mkdtemp(prefix="p01-bench-", dir=Path.home() / ".cache"))
    (tmp / "raw").symlink_to(raw_src)
    timings: dict[str, float] = {}

    def timed(name, fn):
        t = time.perf_counter()
        out = fn()
        timings[name] = round(time.perf_counter() - t, 2)
        return out

    timed("bronze_silver_all_months", lambda: run_all(tmp, workers=4))
    gold = timed("gold", lambda: write_gold(tmp / "silver", tmp / "gold"))
    env = {
        **os.environ,
        "P01_GOLD_DIR": str(tmp / "gold"),
        "P01_DBT_DB": str(tmp / "marts.duckdb"),
        "DBT_TARGET_PATH": str(tmp / "dbt_target"),
        "DBT_LOG_PATH": str(tmp / "dbt_logs"),
    }
    timed(
        "dbt_build",
        lambda: subprocess.run(
            ["uv", "run", "dbt", "build", "--profiles-dir", "."],
            cwd="dbt",
            env=env,
            check=True,
            capture_output=True,
        ),
    )
    timed("checks", lambda: run_checks(tmp / "silver", tmp / "bronze") + gold_checks(tmp / "gold"))

    def size_mb(p: Path) -> float:
        return round(sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e6, 1)

    result = {
        "machine": f"{platform.machine()} macOS {platform.mac_ver()[0]}, {os.cpu_count()} cores",
        "workers": 4,
        "timings_seconds": timings,
        "total_seconds": round(sum(timings.values()), 1),
        "peak_rss_mb_parent": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 0),
        "raw_mb": size_mb(raw_src),
        "bronze_mb": size_mb(tmp / "bronze"),
        "silver_mb": size_mb(tmp / "silver"),
        "gold_mb": size_mb(tmp / "gold"),
        "gold_rows": gold["rows"],
        "cost_usd": 0.0,
        "cost_note": "local run: no cloud resources were created",
    }
    Path("docs/benchmark.json").write_text(json.dumps(result, indent=2))
    shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":  # required: run_all uses a spawn-based process pool on macOS
    main()
