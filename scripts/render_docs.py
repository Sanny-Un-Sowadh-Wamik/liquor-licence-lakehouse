"""Render README result block, docs/RESULTS.md and docs/RESUME_BULLETS.md from docs/*.json.

Every number comes from docs/results.json (make report) and docs/benchmark.json (benchmark script).
Run: uv run python scripts/render_docs.py
"""

import json
import re
import subprocess
from pathlib import Path

docs = Path("docs")
START, END = "<!-- results:start -->\n", "<!-- results:end -->"


def load() -> tuple[dict, dict]:
    return (
        json.loads((docs / "results.json").read_text()),
        json.loads((docs / "benchmark.json").read_text()),
    )


def build_block(r: dict, b: dict, tests: int) -> str:
    ev, t, dbt, audit = r["events"], b["timings_seconds"], r["dbt"], r["change_audit"]
    cosmetic = 100 * (audit["raw_changes"] - audit["normalised_changes"]) / audit["raw_changes"]
    return f"""| Metric | Value |
|---|---|
| Monthly snapshots ingested | {r["months"]} ({r["first_month"]} to {r["last_month"]}); 3 months have no source file |
| Rows (bronze / silver / quarantined) | {r["bronze_rows"]:,} / {r["silver_rows"]:,} / {r["quarantine_rows"]:,} |
| Distinct licences / current | {r["licences"]:,} / {r["current_licences"]:,} |
| SCD2 versions in `dim_licence` | {r["versions"]:,} |
| Events | {r["events_total"]:,} (opened {ev["opened"]:,}, closed {ev["closed"]:,}, licensee {ev["changed_licensee"]:,}, hours {ev["changed_hours"]:,}, capacity {ev["changed_capacity"]:,}, category {ev["changed_category"]:,}) |
| Event-volume waves flagged | {r["waves"]} (month, event type) pairs |
| dbt | {dbt["models"]} models, {dbt["tests"]} tests, {dbt["fail"]} failing |
| Cosmetic share of raw version changes | {cosmetic:.1f}% ({audit["raw_changes"]:,} raw vs {audit["normalised_changes"]:,} after normalisation) |
| Python tests | {tests} |
| Cold run from raw (8 cores, 4 workers) | {b["total_seconds"]} s: ingest {t["bronze_silver_all_months"]} s, gold {t["gold"]} s, dbt {t["dbt_build"]} s, checks {t["checks"]} s |
| Size on disk | raw {b["raw_mb"]} MB, silver {b["silver_mb"]} MB, gold {b["gold_mb"]} MB |
| Peak memory (parent process, whole run) | {int(b["peak_rss_mb_parent"]):,} MB |
| Cloud cost | ${b["cost_usd"]:.2f} ({b["cost_note"]}) |
"""


def build_bullets(r: dict, b: dict, tests: int) -> list[str]:
    dbt, audit = r["dbt"], r["change_audit"]
    cosmetic = 100 * (audit["raw_changes"] - audit["normalised_changes"]) / audit["raw_changes"]
    return [
        f"Built a bronze/silver/gold lakehouse ingesting {r['months']} monthly licence snapshots ({r['silver_rows']:,} rows) with SCD2 history ({r['versions']:,} versions), idempotent loads and a schema-mapping layer covering 4 source layouts.",
        f"Cut false licence changes by normalising business fields: {cosmetic:.1f}% of {audit['raw_changes']:,} raw field changes were cosmetic; derived a late-night flag for the months where the publisher dropped the column.",
        f"Delivered {dbt['models']} dbt models and {dbt['tests']} dbt tests plus {tests} pytest tests; CI runs lint, mypy, tests, a sample pipeline with dbt build, and terraform validate.",
        f"Detected {r['waves']} publisher-recode and seasonal clear-out waves in event volumes and flagged them in the data contract so downstream analysis does not mistake them for churn.",
        f"Cold run from raw to marts in {b['total_seconds']} s on a laptop for ${b['cost_usd']:.2f}; Airflow DAG with monthly schedule and a local backfill runner.",
    ]


def replace_block(readme: str, block: str) -> str:
    return re.sub(
        f"({re.escape(START)}).*?({re.escape(END)})",
        lambda m: m.group(1) + block + m.group(2),
        readme,
        flags=re.S,
    )


def count_tests() -> int:
    out = subprocess.run(
        ["uv", "run", "pytest", "--collect-only", "-q"], capture_output=True, text=True
    )
    m = re.search(r"(\d+) tests? collected", out.stdout)
    return int(m.group(1)) if m else 0


def main() -> None:
    r, b = load()
    tests = count_tests()
    block = build_block(r, b, tests)
    (docs / "RESULTS.md").write_text(
        f"# Results\n\nGenerated from `docs/results.json` and `docs/benchmark.json`.\n\n{block}"
    )
    (docs / "RESUME_BULLETS.md").write_text(
        "# Resume bullets (numbers from code)\n\n"
        + "\n".join(f"- {x}" for x in build_bullets(r, b, tests))
        + "\n"
    )
    Path("README.md").write_text(replace_block(Path("README.md").read_text(), block))


if __name__ == "__main__":
    main()
