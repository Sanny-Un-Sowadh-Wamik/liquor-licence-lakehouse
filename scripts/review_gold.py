"""Audit the gold tables: keys, nulls, event noise, residual typos. Prints only; writes nothing.

Run: uv run python scripts/review_gold.py
"""

import duckdb

c = duckdb.connect()
for t in (
    "dim_licence",
    "fact_licence_event",
    "fact_licence_snapshot",
    "dim_suburb",
    "dim_category",
    "dim_date",
):
    c.sql(f"create view {t} as select * from 'data/gold/{t}.parquet'")


def q(title: str, sql: str) -> None:
    print(f"\n## {title}")
    for r in c.sql(sql).fetchall():
        print("  ", r)


q(
    "row counts",
    "select 'dim_licence', count(*) from dim_licence union all "
    "select 'event', count(*) from fact_licence_event union all select 'snapshot', count(*) from fact_licence_snapshot",
)
q(
    "null keys / fields in dim_licence (rows, null suburb_key, null category_key, null suburb, null postcode, "
    "null lat, null capacity, null licensee)",
    "select count(*), count(*) filter (where suburb_key is null), count(*) filter (where category_key is null), "
    "count(*) filter (where suburb is null), count(*) filter (where postcode is null), "
    "count(*) filter (where latitude is null), count(*) filter (where max_capacity is null), "
    "count(*) filter (where licensee is null) from dim_licence",
)
q(
    "dim_suburb: duplicate (suburb,postcode) keys / suburbs with >1 postcode",
    "select (select count(*) from (select suburb,postcode from dim_suburb group by 1,2 having count(*)>1)), "
    "(select count(*) from (select suburb from dim_suburb where suburb is not null group by 1 having count(distinct postcode)>1))",
)
q(
    "valid_to consistency: current with valid_to / non-current without",
    "select count(*) filter (where is_current and valid_to is not null), "
    "count(*) filter (where not is_current and valid_to is null) from dim_licence",
)
q(
    "adjacent versions with identical hash (should be 0 within a spell)",
    "select count(*) from (select spell_no, change_hash, lag(change_hash) over (partition by licence_num order by version_no) p, "
    "lag(spell_no) over (partition by licence_num order by version_no) ps from dim_licence) where p = change_hash and ps = spell_no",
)
q(
    "changed_hours: top transitions (old -> new)",
    "select old_value, new_value, count(*) from fact_licence_event where event_type='changed_hours' "
    "group by 1,2 order by 3 desc limit 8",
)
q(
    "changed_capacity: null<->value vs value<->value",
    "select case when old_value is null then 'null->value' when new_value is null then 'value->null' else 'value->value' end, "
    "count(*) from fact_licence_event where event_type='changed_capacity' group by 1",
)
q(
    "changed_licensee: name similarity of old vs new (jaro-winkler)",
    "select case when jaro_winkler_similarity(old_value,new_value)>=0.95 then '>=0.95 (likely typo/rename)' "
    "when jaro_winkler_similarity(old_value,new_value)>=0.85 then '0.85-0.95' else '<0.85 (different party)' end, count(*) "
    "from fact_licence_event where event_type='changed_licensee' group by 1 order by 1",
)
q(
    "changed_licensee: sample of the highest-similarity pairs",
    "select old_value,new_value from fact_licence_event where event_type='changed_licensee' "
    "and jaro_winkler_similarity(old_value,new_value)>=0.95 order by random() limit 8",
)
q(
    "uncertain events by type",
    "select event_type, count(*) filter (where month_uncertain), count(*) from fact_licence_event group by 1",
)
q(
    "events in months right after a gap (2022-06, 2024-06, 2025-04)",
    "select strftime(event_month,'%Y-%m'), event_type, count(*) from fact_licence_event "
    "where strftime(event_month,'%Y-%m') in ('2022-06','2024-06','2025-04') and not left_censored group by 1,2 order by 1,3 desc",
)
q(
    "LIQUORLAND-like licensees: current licences",
    "select count(distinct licence_num) from dim_licence where is_current and (licensee ilike '%liquorland%' or trading_as ilike '%liquorland%')",
)
q(
    "a licence with many versions (timeline)",
    "with t as (select licence_num from dim_licence group by 1 order by count(*) desc limit 1) "
    "select d.licence_num, d.version_no, d.spell_no, d.valid_from, d.last_seen_month, d.licensee, d.category, d.max_capacity "
    "from dim_licence d join t using (licence_num) order by version_no limit 12",
)
q(
    "late-night licences current by category",
    "select category, count(*) filter (where trades_after_11pm), count(*) from dim_licence where is_current group by 1 order by 2 desc limit 6",
)
q(
    "current licences by metro/regional and null region",
    "select metro_regional, count(*) from dim_licence where is_current group by 1",
)
