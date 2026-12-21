"""Gold data contract: column documentation and the generated docs/SCHEMA.md (consumed by P2/P4/P6)."""

from __future__ import annotations

from pathlib import Path

import duckdb

DOCS: dict[str, tuple[str, dict[str, str]]] = {
    "dim_licence": (
        "SCD Type 2. One row per licence *version*: a run of consecutive snapshot months with the same "
        "normalised business fields (licensee, trading name, category, trading hours, capacity, address, "
        "suburb, postcode). Council, region, coordinates, gaming and raw hours text are carried as "
        "latest-in-version values and never start a new version.",
        {
            "licence_key": "Surrogate key of the version (join target of fact_licence_snapshot).",
            "licence_num": "Publisher licence number, text (keep leading zeros).",
            "spell_no": "1 for the first run of presence; +1 each time the licence disappears and returns.",
            "version_no": "Version counter per licence, 1-based, across spells.",
            "licensee": "Licensee name as first published in this version.",
            "trading_as": "Trading name as first published in this version.",
            "category": "One of 14 canonical categories (dim_category).",
            "trading_hours": "Trading-hours text, latest in version (wording drifts; see standards.hours_class).",
            "after_11pm": "Raw publisher code (0, 1-8, 24, 88, 99); NULL from 2026-06 when the column was dropped.",
            "trades_after_11pm": "True when the licence trades past 11 pm. From the code, else from the hours text.",
            "max_capacity": "Maximum patron capacity; NULL when blank.",
            "address": "Premises street address as first published in this version.",
            "suburb": "Upper-case suburb; NULL for '[Not applicable]' placeholders.",
            "postcode": "4-digit postcode; NULL when missing or invalid.",
            "council": "Council, with renames mapped to the current name (Moreland -> Merri-bek).",
            "region": "Publisher region, latest in version (reclassified in 2025-11, so not versioned).",
            "metro_regional": "'Metro' or 'Regional', latest in version.",
            "latitude": "Latest non-null latitude in the version (geocoder refreshes do not version).",
            "longitude": "Latest non-null longitude in the version.",
            "gaming": "EGM venue flag; last known value, NULL for licences first seen from 2026-06 (column dropped).",
            "valid_from": "First snapshot month of the version (inclusive, first day of month).",
            "valid_to": "Last snapshot month of the version (inclusive); NULL when is_current.",
            "last_seen_month": "Last snapshot month in which the version was observed (never NULL).",
            "is_current": "True when the version is present in the latest snapshot month.",
            "change_hash": "md5 of the normalised business fields; equal hash = same version content.",
            "months_in_version": "Number of snapshot months observed in the version.",
            "suburb_key": "Key into dim_suburb (suburb + postcode).",
            "category_key": "Key into dim_category.",
        },
    ),
    "fact_licence_snapshot": (
        "Grain: licence x observed snapshot month. 59 calendar months exist, 56 are observed "
        "(2022-05, 2024-05 and 2025-03 have no source file).",
        {
            "licence_num": "Publisher licence number.",
            "snapshot_month": "First day of the snapshot month.",
            "licence_key": "Version of dim_licence in force that month.",
            "spell_no": "Spell of presence (see dim_licence).",
            "version_no": "Version number (see dim_licence).",
            "trades_after_11pm": "Late-night flag for that month.",
            "max_capacity": "Capacity for that month; NULL when blank.",
            "gaming": "EGM flag for that month; NULL from 2026-06.",
            "is_first_seen_month": "True in the first month the licence is ever observed.",
            "in_left_censored_cohort": "True for licences already present in the first snapshot (2022-01).",
        },
    ),
    "fact_licence_event": (
        "Grain: one row per licence event. Event month is the first observed month in which the event "
        "is visible. No open/close dates exist in the source; these are inferred from snapshots.",
        {
            "event_key": "Surrogate key.",
            "licence_num": "Publisher licence number.",
            "event_type": "opened | closed | changed_hours | changed_licensee | changed_capacity | changed_category.",
            "event_month": "First day of the first observed month showing the event.",
            "is_reopen": "True for an 'opened' event after an earlier disappearance of the same number.",
            "left_censored": "True for 'opened' events of the 2022-01 cohort: the real opening is unknown.",
            "month_uncertain": "True when the previous calendar month was never observed (real date may be a month earlier).",
            "category": "Licence category at the event (for 'closed', the last category held).",
            "is_reissue_wave": "True for the 2022-11 Limited -> Remote Seller's re-issue (new numbers, not real churn).",
            "in_event_wave": "True when this event type has >5x its median monthly volume (>=200 events) that month: a publisher recode or seasonal clear-out wave, e.g. 2026-04 hours, July closures.",
            "is_transient": "True for a change event that reverts within 2 months (A -> B -> A): likely a data wobble, not a real change.",
            "involves_null": "True for change events where exactly one side is NULL (a value filled in or blanked), e.g. capacity added.",
            "old_value": "Previous value for change events (raw text).",
            "new_value": "New value for change events (raw text).",
        },
    ),
    "dim_suburb": (
        "Grain: suburb + postcode as published; council/region are the latest values seen.",
        {
            "suburb_key": "Surrogate key.",
            "suburb": "Upper-case suburb (may be NULL).",
            "postcode": "4-digit postcode (may be NULL).",
            "council": "Latest council (renames mapped).",
            "region": "Latest region.",
            "metro_regional": "Latest 'Metro' / 'Regional'.",
        },
    ),
    "dim_category": (
        "The 14 canonical licence categories. category_group is a project grouping, not a publisher field.",
        {
            "category_key": "Surrogate key.",
            "category": "Canonical category name.",
            "category_group": "Project grouping (Hospitality, Late night, Packaged liquor, Club, ...).",
            "is_late_night_licence": "True for the three 'Late night (...)' licence categories.",
        },
    ),
    "dim_date": (
        "One row per calendar month from the first to the last snapshot, including unobserved months.",
        {
            "snapshot_month": "First day of month.",
            "year": "Calendar year.",
            "quarter": "Calendar quarter.",
            "month": "Month number.",
            "month_name": "Month name.",
            "financial_year": "Australian financial year (Jul-Jun), e.g. FY2023 = Jul 2022 - Jun 2023.",
            "is_snapshot_available": "False for months with no source file.",
            "is_first_snapshot": "True for the first snapshot month (the left-censoring boundary).",
        },
    ),
}


def schema_markdown(gold_dir: Path) -> str:
    out = [
        "# Gold schema (data contract)",
        "",
        "Generated by `make schema` from the Parquet files in `data/gold/`; do not edit by hand.",
        "Months are DATE values on the first day of the month. Source: Liquor Control Victoria, "
        "CC BY 4.0 (see DATA_SOURCES.md).",
        "",
    ]
    for table, (desc, cols) in DOCS.items():
        info = duckdb.sql(f"describe select * from '{gold_dir}/{table}.parquet'").fetchall()
        n = duckdb.sql(f"select count(*) from '{gold_dir}/{table}.parquet'").fetchone()
        out += [
            f"## {table}",
            "",
            desc,
            "",
            f"Rows: {n[0] if n else 0:,}",
            "",
            "| column | type | description |",
            "|---|---|---|",
        ]
        for name, dtype, *_ in info:
            out.append(f"| {name} | {dtype} | {cols.get(name, '**UNDOCUMENTED**')} |")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    Path("docs").mkdir(exist_ok=True)
    Path("docs/SCHEMA.md").write_text(schema_markdown(Path("data/gold")), encoding="utf8")
    print("wrote docs/SCHEMA.md")
