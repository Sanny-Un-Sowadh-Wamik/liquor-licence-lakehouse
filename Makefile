# venv lives outside ~/Desktop: iCloud-synced folders made imports ~8x slower on the dev laptop
export UV_PROJECT_ENVIRONMENT ?= $(HOME)/.venvs/p01-liquor-lakehouse

.PHONY: docs terraform-validate demo-sample backfill monthly export-marts report dbt schema demo gold checks ingest-all ingest setup lint test typecheck fetch demo clean
setup:
	uv sync
lint:
	uv run ruff check src tests scripts orchestration && uv run ruff format --check src tests scripts orchestration
typecheck:
	uv run mypy src
test:
	uv run pytest -q
fetch:  ## download raw monthly files listed in manifest/sources.csv (2 s between requests)
	PYTHONPATH=src uv run python -m liquor_lakehouse.download manifest/sources.csv data/raw manifest/downloads.csv
clean:
	rm -rf data/bronze data/silver data/gold .pytest_cache .ruff_cache
ingest:  ## make ingest MONTH=2022-01 (raw -> bronze -> silver)
	PYTHONPATH=src uv run python -m liquor_lakehouse.pipeline ingest --month $(MONTH)

ingest-all:  ## raw -> bronze -> silver for every month in data/raw (4 workers)
	PYTHONPATH=src uv run python -m liquor_lakehouse.pipeline ingest-all

checks:  ## silver data-quality checks on data/silver
	PYTHONPATH=src uv run python -m liquor_lakehouse.checks

gold:  ## silver -> gold (SCD2 dimension, events, snapshot fact, small dimensions)
	PYTHONPATH=src uv run python -m liquor_lakehouse.pipeline gold

demo: ingest-all gold schema checks  ## raw files in data/raw -> gold + quality checks (run `make fetch` first)

schema:  ## regenerate docs/SCHEMA.md from data/gold
	PYTHONPATH=src uv run python -m liquor_lakehouse.contract

dbt:  ## build and test marts with dbt-duckdb (target dir and logs kept off iCloud Desktop)
	mkdir -p $(HOME)/.cache/p01-dbt
	cd dbt && DBT_TARGET_PATH=$(HOME)/.cache/p01-dbt/target DBT_LOG_PATH=$(HOME)/.cache/p01-dbt/logs uv run dbt build --profiles-dir .

export-marts:  ## dbt marts -> data/gold/marts/*.parquet and release zip
	PYTHONPATH=src uv run python -m liquor_lakehouse.export bundle

report:  ## data-quality report + results.json from the current data/ run
	PYTHONPATH=src uv run python -m liquor_lakehouse.report

SAMPLE_DIR ?= $(HOME)/.cache/p01-sample
demo-sample:  ## CI-sized pipeline from the pseudonymised sample: silver -> gold -> dbt marts -> checks
	rm -rf $(SAMPLE_DIR) && mkdir -p $(SAMPLE_DIR)
	PYTHONPATH=src uv run python -m liquor_lakehouse.sample load $(SAMPLE_DIR)/silver
	PYTHONPATH=src uv run python -m liquor_lakehouse.pipeline gold --data $(SAMPLE_DIR)
	mkdir -p $(HOME)/.cache/p01-dbt
	cd dbt && P01_GOLD_DIR=$(SAMPLE_DIR)/gold P01_DBT_DB=$(SAMPLE_DIR)/marts.duckdb DBT_TARGET_PATH=$(HOME)/.cache/p01-dbt/target DBT_LOG_PATH=$(HOME)/.cache/p01-dbt/logs uv run dbt build --profiles-dir .

backfill:  ## make backfill FROM=2022-01 TO=2026-11
	PYTHONPATH=src uv run python -m liquor_lakehouse.orchestrate backfill --from $(FROM) --to $(TO)

monthly:  ## discover + fetch + process new months (needs P01_ALLOW_ROBOTS_DISALLOWED_FILES=1)
	PYTHONPATH=src uv run python -m liquor_lakehouse.orchestrate monthly

docs:  ## regenerate README results and RESULTS.md from the JSON outputs
	PYTHONPATH=src uv run python scripts/render_docs.py

terraform-validate:  ## needs a terraform binary on PATH
	cd infra/terraform && terraform fmt -check -recursive && terraform init -backend=false -input=false && terraform validate
