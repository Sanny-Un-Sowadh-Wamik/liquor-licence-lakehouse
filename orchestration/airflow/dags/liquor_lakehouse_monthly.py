"""Airflow DAG for the monthly licence lakehouse run.

Not executed in CI, because Airflow is not installed there. It has the same task graph as
`python -m liquor_lakehouse.orchestrate monthly`. The publisher posts each month's file in the
first ~10 days of the next month, so the DAG runs on the 10th. `catchup=True` with
`max_active_runs=1` gives a backfill:

    airflow dags backfill -s 2022-02-01 -e 2026-12-01 liquor_lakehouse_monthly

Downloading needs P01_ALLOW_ROBOTS_DISALLOWED_FILES=1 in the worker's environment
(DECISIONS.md ADR-001).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

REPO = "{{ var.value.get('liquor_repo', '/opt/liquor-lakehouse') }}"

with DAG(
    dag_id="liquor_lakehouse_monthly",
    schedule="0 6 10 * *",
    start_date=datetime(2022, 2, 1),
    catchup=True,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=15), "owner": "data-eng"},
    tags=["liquor", "lakehouse"],
) as dag:

    def sh(task_id: str, cmd: str) -> BashOperator:
        return BashOperator(task_id=task_id, bash_command=f"cd {REPO} && {cmd}")

    discover = sh(
        "discover_and_fetch", 'test "$P01_ALLOW_ROBOTS_DISALLOWED_FILES" = 1 && make fetch'
    )
    ingest = sh("ingest_bronze_silver", "make ingest-all")
    checks = sh("silver_checks", "make checks")
    gold = sh("build_gold", "make gold")
    marts = sh("dbt_build", "make dbt")
    export = sh("export_marts_and_report", "make export-marts report")

    discover >> ingest >> checks >> gold >> marts >> export
