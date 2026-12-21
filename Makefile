# venv lives outside ~/Desktop: iCloud-synced folders made imports ~8x slower on the dev laptop
export UV_PROJECT_ENVIRONMENT ?= $(HOME)/.venvs/p01-liquor-lakehouse

.PHONY: schema demo gold checks ingest-all ingest setup lint test typecheck fetch demo clean
setup:
	uv sync
lint:
	uv run ruff check src tests scripts && uv run ruff format --check src tests scripts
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
