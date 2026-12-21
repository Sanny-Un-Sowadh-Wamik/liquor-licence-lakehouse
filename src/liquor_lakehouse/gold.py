"""Gold layer: SCD2 licence dimension, licence events, snapshot fact and small dimensions.

Timeline rules
- "Observed months" are the snapshot months that exist. A month with no file (publisher link dead) is
  not an observation: a licence seen before and after it is one continuous spell, not closed + reopened.
- A *spell* is a run of consecutive observed months in which the licence is present. A licence that
  disappears and returns has several spells (reopened).
- A *version* is a run of a spell with the same `change_hash`. `valid_from`/`last_seen_month` are both
  inclusive snapshot months; `valid_to` is NULL for versions still present in the latest month.
- `change_hash` covers only business fields, after normalisation (see standards.norm_*), so cosmetic edits,
  geocoder refreshes, council renames and layout changes do not create versions.
- Event months are the first observed month in which the change is visible. `month_uncertain` is true when
  the preceding calendar month was never observed, so the real date may be up to a month earlier.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow.parquet as pq

from .standards import CATEGORIES, hours_class, norm_address, norm_licensee, norm_text

INPUT_COLUMNS = (
    "licence_num",
    "snapshot_month",
    "licensee",
    "trading_as",
    "category",
    "trading_hours",
    "after_11pm",
    "trades_after_11pm",
    "max_capacity",
    "address",
    "suburb",
    "postcode",
    "latitude",
    "longitude",
    "council",
    "region",
    "metro_regional",
    "gaming",
)

CATEGORY_GROUPS = {
    "General Licence": "Hospitality",
    "On-Premises Licence": "Hospitality",
    "Restaurant and cafe Licence": "Hospitality",
    "Late night (general) Licence": "Late night",
    "Late night (on-premises) Licence": "Late night",
    "Late night (packaged liquor) Licence": "Late night",
    "Packaged Liquor Licence": "Packaged liquor",
    "Full Club Licence": "Club",
    "Restricted Club Licence": "Club",
    "Producer's Licence": "Producer / pre-retail",
    "Pre-retail Licence": "Producer / pre-retail",
    "Limited Licence": "Limited / permit",
    "BYO Permit": "Limited / permit",
    "Remote Seller's Licence": "Remote seller",
}

# SQL fragments: hash over normalised business fields vs the same fields as published.
_NORM_HASH = (
    "md5(concat_ws('|', coalesce(licensee_n,'~'), coalesce(trading_as_n,'~'), coalesce(category,'~'), "
    "coalesce(hours_class,'~'), coalesce(cast(max_capacity as varchar),'~'), "
    "coalesce(address_n,'~'), coalesce(suburb,'~'), coalesce(postcode,'~')))"
)
_RAW_HASH = (
    "md5(concat_ws('|', coalesce(licensee,'~'), coalesce(trading_as,'~'), coalesce(category,'~'), "
    "coalesce(trading_hours,'~'), coalesce(cast(max_capacity as varchar),'~'), "
    "coalesce(address,'~'), coalesce(suburb,'~'), coalesce(postcode,'~')))"
)


def _map_unique(s: pd.Series, fn) -> pd.Series:
    uniq = s.dropna().unique()
    return s.map({u: fn(u) for u in uniq})


def prepare(snap: pd.DataFrame) -> pd.DataFrame:
    """Add normalised columns used for change detection."""
    df = snap.loc[:, list(INPUT_COLUMNS)].copy()
    df["licensee_n"] = _map_unique(df["licensee"], norm_licensee)
    df["trading_as_n"] = _map_unique(df["trading_as"], norm_text)
    df["address_n"] = _map_unique(df["address"], norm_address)
    df["hours_class"] = _map_unique(df["trading_hours"], hours_class)
    return df


_VERSIONS_SQL = f"""
create or replace table months as
  select snapshot_month, row_number() over (order by snapshot_month) as idx
  from (select distinct snapshot_month from snap);

create or replace table ordered as
  select snap.*, m.idx, {_NORM_HASH} as change_hash, {_RAW_HASH} as raw_hash,
         lag(m.idx) over w as pidx, lag({_NORM_HASH}) over w as phash
  from snap join months m using (snapshot_month)
  window w as (partition by licence_num order by m.idx);

create or replace table numbered as
  select *,
    cast(sum(cast(pidx is null or idx - pidx > 1 as int)) over (
        partition by licence_num order by idx rows unbounded preceding) as integer) as spell_no,
    cast(sum(cast(pidx is null or idx - pidx > 1 or change_hash <> phash as int)) over (
        partition by licence_num order by idx rows unbounded preceding) as integer) as version_no
  from ordered;

create or replace table versions as
  select licence_num, spell_no, version_no,
    min(snapshot_month) as valid_from, max(snapshot_month) as last_seen_month,
    count(*) as months_in_version,
    min(idx) as from_idx, max(idx) as to_idx,
    any_value(change_hash) as change_hash,
    arg_min(licensee, idx) as licensee, arg_min(licensee_n, idx) as licensee_n,
    arg_min(trading_as, idx) as trading_as,
    arg_min(category, idx) as category, arg_min(max_capacity, idx) as max_capacity,
    arg_min(address, idx) as address, arg_min(suburb, idx) as suburb,
    arg_min(postcode, idx) as postcode,
    arg_min(hours_class, idx) as hours_class_first,
    arg_max(trading_hours, idx) as trading_hours, arg_max(after_11pm, idx) as after_11pm,
    arg_max(trades_after_11pm, idx) as trades_after_11pm,
    arg_max(council, idx) as council, arg_max(region, idx) as region,
    arg_max(metro_regional, idx) as metro_regional,
    arg_max(latitude, idx) filter (where latitude is not null) as latitude,
    arg_max(longitude, idx) filter (where longitude is not null) as longitude,
    arg_max(gaming, idx) filter (where gaming is not null) as gaming
  from numbered group by licence_num, spell_no, version_no;
"""


def build_tables(snap: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Pure function: silver-like snapshot rows in, gold tables out."""
    df = prepare(snap)
    con = duckdb.connect()
    con.register("snap", df)
    con.sql(_VERSIONS_SQL)
    con.sql(
        "create or replace table cal as select snapshot_month, idx, "
        "exists(select 1 from months m2 where m2.snapshot_month = strftime("
        "cast(m.snapshot_month || '-01' as date) - interval 1 month, '%Y-%m')) as prev_observed "
        "from months m"
    )
    first_idx = con.sql("select min(idx) from months").fetchone()
    last_idx = con.sql("select max(idx) from months").fetchone()
    assert first_idx and last_idx
    f_idx, l_idx = int(first_idx[0]), int(last_idx[0])

    con.sql(
        f"""
        create or replace table dim_licence as
        select row_number() over (order by licence_num, version_no) as licence_key,
               licence_num, spell_no, version_no, licensee, trading_as, category, trading_hours,
               after_11pm, trades_after_11pm, max_capacity, address, suburb, postcode, council,
               region, metro_regional, latitude, longitude, gaming,
               cast(valid_from || '-01' as date) as valid_from,
               case when to_idx = {l_idx} then null
                    else cast(last_seen_month || '-01' as date) end as valid_to,
               cast(last_seen_month || '-01' as date) as last_seen_month,
               to_idx = {l_idx} as is_current, change_hash, months_in_version,
               from_idx, to_idx
        from versions order by licence_num, version_no;
        """
    )

    # ---- events ----------------------------------------------------------------------------
    con.sql(
        f"""
        create or replace table vp as
        select v.*, lag(spell_no) over w as p_spell, lag(licensee_n) over w as p_licensee_n,
               lag(licensee) over w as p_licensee, lag(category) over w as p_category,
               lag(hours_class_first) over w as p_hours, lag(trading_hours) over w as p_trading_hours,
               lag(max_capacity) over w as p_capacity,
               lead(spell_no) over w as n_spell, lead(licensee_n) over w as n_licensee_n,
               lead(category) over w as n_category, lead(hours_class_first) over w as n_hours,
               lead(max_capacity) over w as n_capacity
        from versions v window w as (partition by licence_num order by version_no);

        create or replace table ev as
        -- opened (first version of each spell)
        select licence_num, 'opened' as event_type, valid_from as em, from_idx as eidx,
               cast(spell_no > 1 as boolean) as is_reopen,
               cast(spell_no = 1 and from_idx = {f_idx} as boolean) as left_censored,
               cast(null as varchar) as old_value, cast(null as varchar) as new_value, category,
               false as is_transient
        from vp where p_spell is null or p_spell <> spell_no
        union all
        -- changes inside a spell
        select licence_num, 'changed_licensee', valid_from, from_idx, false, false, p_licensee, licensee, category,
               coalesce(n_spell = spell_no and months_in_version <= 2 and n_licensee_n is not distinct from p_licensee_n, false)
        from vp where p_spell = spell_no and licensee_n is distinct from p_licensee_n
        union all
        select licence_num, 'changed_category', valid_from, from_idx, false, false, p_category, category, category,
               coalesce(n_spell = spell_no and months_in_version <= 2 and n_category is not distinct from p_category, false)
        from vp where p_spell = spell_no and category is distinct from p_category
        union all
        select licence_num, 'changed_hours', valid_from, from_idx, false, false,
               p_trading_hours, trading_hours, category,
               coalesce(n_spell = spell_no and months_in_version <= 2 and n_hours is not distinct from p_hours, false)
        from vp where p_spell = spell_no and hours_class_first is distinct from p_hours
        union all
        select licence_num, 'changed_capacity', valid_from, from_idx, false, false,
               cast(p_capacity as varchar), cast(max_capacity as varchar), category,
               coalesce(n_spell = spell_no and months_in_version <= 2 and n_capacity is not distinct from p_capacity, false)
        from vp where p_spell = spell_no and max_capacity is distinct from p_capacity
        union all
        -- closed: last version of a spell that ends before the latest observed month
        select v.licence_num, 'closed', m.snapshot_month, v.to_idx + 1, false, false, null, null, v.category, false
        from vp v join months m on m.idx = v.to_idx + 1
        where v.to_idx < {l_idx}
          and not exists (select 1 from versions v2 where v2.licence_num = v.licence_num
                          and v2.spell_no = v.spell_no and v2.version_no = v.version_no + 1);
        """
    )
    con.sql(
        """
        create or replace table fact_licence_event as
        select row_number() over (order by e.licence_num, e.eidx, e.event_type) as event_key,
               e.licence_num, e.event_type, cast(e.em || '-01' as date) as event_month,
               e.is_reopen, e.left_censored,
               (e.eidx > 1 and not coalesce((select prev_observed from cal c where c.idx = e.eidx), true))
                 as month_uncertain,
               e.category,
               (strftime(cast(e.em || '-01' as date), '%Y-%m') = '2022-11' and (
                  (e.event_type = 'opened' and e.category = 'Remote Seller''s Licence')
                  or (e.event_type = 'closed' and e.category = 'Limited Licence'))) as is_reissue_wave,
               e.is_transient,
               (e.event_type like 'changed_%' and ((e.old_value is null) <> (e.new_value is null))) as involves_null,
               e.old_value, e.new_value
        from ev e order by e.licence_num, e.eidx, e.event_type;
        """
    )

    # volume waves: a month where one event type is >5x its median monthly count (and >= 200 events)
    # is a publisher recode or seasonal clear-out wave rather than ordinary churn.
    con.sql(
        """
        create or replace table fact_licence_event as
        with m as (select event_type, event_month, count(*) n from fact_licence_event
                   where not left_censored group by 1, 2),
             med as (select event_type, median(n) md from m group by 1),
             wave as (select m.event_type, m.event_month from m join med using (event_type)
                      where m.n >= 200 and m.n > 5 * med.md)
        select f.*, (w.event_type is not null) as in_event_wave
        from fact_licence_event f left join wave w using (event_type, event_month)
        order by f.event_key
        """
    )

    # ---- snapshot fact ---------------------------------------------------------------------
    con.sql(
        f"""
        create or replace table fact_licence_snapshot as
        select n.licence_num, cast(n.snapshot_month || '-01' as date) as snapshot_month,
               d.licence_key, n.spell_no, n.version_no, n.trades_after_11pm,
               n.max_capacity, n.gaming,
               (n.spell_no = 1 and n.idx = (select min(idx) from numbered x
                                            where x.licence_num = n.licence_num)) as is_first_seen_month,
               (n.spell_no = 1 and n.idx = {f_idx}) as in_left_censored_cohort
        from numbered n join dim_licence d
          on d.licence_num = n.licence_num and d.spell_no = n.spell_no and d.version_no = n.version_no
        order by n.licence_num, n.idx;
        """
    )

    # ---- small dimensions ------------------------------------------------------------------
    out: dict[str, pd.DataFrame] = {
        "dim_licence": con.sql("select * exclude (from_idx, to_idx) from dim_licence").df(),
        "fact_licence_event": con.sql("select * from fact_licence_event").df(),
        "fact_licence_snapshot": con.sql("select * from fact_licence_snapshot").df(),
    }
    out["dim_category"] = pd.DataFrame(
        {
            "category_key": range(1, len(CATEGORIES) + 1),
            "category": list(CATEGORIES),
            "category_group": [CATEGORY_GROUPS[c] for c in CATEGORIES],
            "is_late_night_licence": [c.startswith("Late night") for c in CATEGORIES],
        }
    )
    out["dim_suburb"] = con.sql(
        """
        select row_number() over (order by suburb nulls first, postcode nulls first) as suburb_key,
               suburb, postcode, council, region, metro_regional
        from (select suburb, postcode,
                     arg_max(council, snapshot_month) as council, arg_max(region, snapshot_month) as region,
                     arg_max(metro_regional, snapshot_month) as metro_regional
              from snap group by suburb, postcode)
        """
    ).df()
    out["dim_date"] = con.sql(
        """
        with allm as (
          select unnest(generate_series(
            cast((select min(snapshot_month) from snap) || '-01' as date),
            cast((select max(snapshot_month) from snap) || '-01' as date), interval 1 month)) as d)
        select cast(d as date) as snapshot_month, year(d) as year, quarter(d) as quarter,
               month(d) as month, strftime(d, '%B') as month_name,
               'FY' || cast(case when month(d) >= 7 then year(d) + 1 else year(d) end as varchar)
                 as financial_year,
               exists(select 1 from months m where m.snapshot_month = strftime(d, '%Y-%m'))
                 as is_snapshot_available,
               strftime(d, '%Y-%m') = (select min(snapshot_month) from months) as is_first_snapshot
        from allm order by d
        """
    ).df()

    # suburb/category keys on the dimension (join on null-safe equality)
    dl = (
        out["dim_licence"]
        .merge(
            out["dim_suburb"][["suburb_key", "suburb", "postcode"]],
            on=["suburb", "postcode"],
            how="left",
        )
        .merge(out["dim_category"][["category_key", "category"]], on="category", how="left")
    )
    out["dim_licence"] = dl.sort_values("licence_key").reset_index(drop=True)

    # how many raw-vs-normalised version transitions (false-change measurement)
    out["_change_audit"] = con.sql(
        """
        select count(*) filter (where raw_hash <> praw) as raw_changes,
               count(*) filter (where change_hash <> phash2) as normalised_changes
        from (select raw_hash, change_hash,
                     lag(raw_hash) over w as praw, lag(change_hash) over w as phash2,
                     idx - lag(idx) over w as step
              from ordered window w as (partition by licence_num order by idx))
        where step = 1
        """
    ).df()
    return out


def load_silver(silver_dir: Path) -> pd.DataFrame:
    cols = ", ".join(INPUT_COLUMNS[2:])
    q = (
        f"select licence_num, snapshot_month, {cols} from read_parquet("
        f"'{silver_dir}/*/data.parquet', hive_partitioning=true, union_by_name=true)"
    )
    return duckdb.sql(q).df()


def write_gold(silver_dir: Path, gold_dir: Path) -> dict:
    tables = build_tables(load_silver(silver_dir))
    audit = tables.pop("_change_audit").iloc[0]
    gold_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, df in tables.items():
        for col in df.columns:  # month columns are calendar dates, not timestamps
            if str(df[col].dtype).startswith("datetime64"):
                df[col] = df[col].dt.date
        tmp = gold_dir / f".{name}.parquet.tmp"
        df.to_parquet(tmp, index=False)
        if pq.ParquetFile(tmp).metadata.num_rows != len(df):
            raise OSError(f"{name}: truncated write")
        tmp.replace(gold_dir / f"{name}.parquet")
        counts[name] = len(df)
    result = {
        "rows": counts,
        "raw_changes": int(audit["raw_changes"]),
        "normalised_changes": int(audit["normalised_changes"]),
    }
    (gold_dir / "_audit.json").write_text(json.dumps(result, indent=2))
    return result
