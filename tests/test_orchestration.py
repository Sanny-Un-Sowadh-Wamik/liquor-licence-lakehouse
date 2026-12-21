import ast
import json
from pathlib import Path

import pytest

from liquor_lakehouse import orchestrate
from liquor_lakehouse.discover import month_of, new_months, parse_resources

HTML = """
<ul>
<li class="resource-item" data-id="aaa">
  <div class="resource-summary"><p>
    October 2026<br/>
  </p></div>
  <a href="https://www.vic.gov.au/sites/default/files/2026-12/Oct.xlsx" class="btn">Go</a>
</li>
<li class="resource-item" data-id="bbb">
  <div class="resource-summary"><p>
    Feb 2025<br/>
  </p></div>
  <a href="https://www.vic.gov.au/sites/default/files/2025-03/Feb.xlsx" class="btn">Go</a>
</li>
</ul>
"""


def test_discover_parses_both_label_styles():
    rows = parse_resources(HTML)
    assert [(r["snapshot_month"], r["format"]) for r in rows] == [
        ("2026-10", "xlsx"),
        ("2025-02", "xlsx"),
    ]
    assert month_of("March 2022") == "2022-03" and month_of("Mar 2022") == "2022-03"
    with pytest.raises(ValueError):
        month_of("Smarch 2022")


def test_new_months_only_returns_unseen():
    live = [{"snapshot_month": "2026-10"}, {"snapshot_month": "2026-11"}]
    assert new_months(live, [{"snapshot_month": "2026-10"}]) == [{"snapshot_month": "2026-11"}]


def test_backfill_skips_missing_months_logs_steps_and_is_resumable(tmp_path: Path, monkeypatch):
    (tmp_path / "raw").mkdir()
    for m in ("2022-01", "2022-03"):
        (tmp_path / "raw" / f"{m}.xlsx").write_bytes(b"x")
    calls: list[str] = []

    def fake(month: str, data: Path) -> dict:
        calls.append(month)
        return {"silver": {"rows_silver": 10}}

    monkeypatch.setattr(orchestrate, "run_month", fake)
    steps = orchestrate.backfill("2022-01", "2022-03", tmp_path, build=False)
    assert calls == ["2022-01", "2022-03"]
    assert [s["step"] for s in steps] == ["ingest:2022-01", "skip:2022-02", "ingest:2022-03"]
    log = [json.loads(x) for x in (tmp_path / "orchestration_log.jsonl").read_text().splitlines()]
    assert all(r["status"] == "ok" for r in log) and len(log) == 3


def test_failed_step_is_logged_and_raised(tmp_path: Path):
    def boom() -> dict:
        raise RuntimeError("nope")

    with pytest.raises(RuntimeError):
        orchestrate.run_step(tmp_path, "x", boom)
    assert json.loads((tmp_path / "orchestration_log.jsonl").read_text())["status"] == "failed"


def test_monthly_refuses_to_download_without_waiver_ack(monkeypatch, tmp_path: Path):
    monkeypatch.delenv(orchestrate.WAIVER_ENV, raising=False)
    with pytest.raises(PermissionError, match="waiver"):
        orchestrate.monthly(tmp_path)


def test_airflow_dag_structure_without_importing_airflow():
    src = Path("orchestration/airflow/dags/liquor_lakehouse_monthly.py").read_text()
    tree = ast.parse(src)  # syntax check
    assert 'dag_id="liquor_lakehouse_monthly"' in src and 'schedule="0 6 10 * *"' in src
    assert "catchup=True" in src and "max_active_runs=1" in src
    chain = [
        n for n in ast.walk(tree) if isinstance(n, ast.Expr) and isinstance(n.value, ast.BinOp)
    ]
    assert chain, "task dependency chain missing"
    ids = [
        c.value for c in ast.walk(tree) if isinstance(c, ast.Constant) and isinstance(c.value, str)
    ]
    for t in (
        "discover_and_fetch",
        "ingest_bronze_silver",
        "silver_checks",
        "build_gold",
        "dbt_build",
    ):
        assert t in ids
