"""End-to-end on the committed pseudonymised sample: runs in CI without any downloaded data."""

from pathlib import Path

import duckdb
import pandas as pd
import pytest

from liquor_lakehouse.checks import gold_checks, run_checks
from liquor_lakehouse.contract import schema_markdown
from liquor_lakehouse.gold import write_gold
from liquor_lakehouse.sample import SAMPLE, load_sample

pytestmark = pytest.mark.skipif(not SAMPLE.exists(), reason="sample not committed")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("sample")
    load_sample(root / "silver")
    write_gold(root / "silver", root / "gold")
    return root


def test_sample_has_no_personal_text(built: Path):
    df = pd.read_parquet(SAMPLE)
    assert df["licensee"].dropna().str.match(r"^LIC-[0-9A-F]{8}$").all()
    assert df["postal_postcode"].isna().all()


def test_gold_invariants_on_sample(built: Path):
    c = duckdb.connect()
    n_sample = len(pd.read_parquet(SAMPLE))
    assert c.sql(
        f"select count(*) from '{built}/gold/fact_licence_snapshot.parquet'"
    ).fetchone() == (n_sample,)
    snap = f"'{built}/gold/fact_licence_snapshot.parquet'"
    assert c.sql(f"select count(*) from {snap} where licence_key is null").fetchone() == (0,)
    ev = f"'{built}/gold/fact_licence_event.parquet'"
    dim = f"'{built}/gold/dim_licence.parquet'"
    opened_closed = c.sql(
        f"""with d as (select licence_num,
                   sum((event_type='opened')::int) - sum((event_type='closed')::int) d
                   from {ev} group by 1),
            cur as (select licence_num, bool_or(is_current) c from {dim} group by 1)
            select count(*) from d join cur using (licence_num) where (d.d = 1) <> cur.c"""
    ).fetchone()
    assert opened_closed == (0,)


def test_checks_run_on_sample_and_report_the_known_gaps(built: Path):
    res = {r["rule"]: r for r in run_checks(built / "silver")}
    assert res["no_snapshot_month_missing"]["missing"] == ["2022-05", "2024-05", "2025-03"]
    assert res["unique_licence_month"]["status"] == "pass"
    assert gold_checks(built / "gold")[0]["rule"] == "event_volume_waves"


def test_committed_schema_md_matches_generated_columns(built: Path):
    generated = schema_markdown(built / "gold")
    assert "UNDOCUMENTED" not in generated
    committed = Path("docs/SCHEMA.md").read_text()

    def cols(md: str) -> set[str]:
        return {
            ln.split("|")[1].strip()
            for ln in md.splitlines()
            if ln.startswith("| ") and "---" not in ln
        }

    assert cols(generated) == cols(committed)
