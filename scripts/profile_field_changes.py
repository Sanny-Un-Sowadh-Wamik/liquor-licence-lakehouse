"""Profile month-to-month field changes in silver (reads data/silver; prints, writes nothing).

Run: uv run python scripts/profile_field_changes.py
The field-change counts quoted in ADR-009 come from this script.
"""

import duckdb

con = duckdb.connect()
con.sql(
    """create table s as select * from read_parquet('data/silver/*/data.parquet', hive_partitioning=true, union_by_name=true)"""
)
con.sql(
    "create table m as select snapshot_month, row_number() over (order by snapshot_month) idx from (select distinct snapshot_month from s)"
)
fields = [
    "licensee",
    "trading_as",
    "category",
    "trading_hours",
    "trades_after_11pm",
    "max_capacity",
    "address",
    "suburb",
    "postcode",
    "council",
    "region",
    "metro_regional",
    "latitude",
    "longitude",
    "gaming",
    "postal_address",
]
sel = ",".join(f"lag({f}) over w p_{f}" for f in fields)
con.sql(
    f"""create table l as select s.*, m.idx, lag(m.idx) over w pidx, {sel} from s join m using(snapshot_month) window w as (partition by licence_num order by m.idx)"""
)
print("total consecutive pairs:", con.sql("select count(*) from l where idx-pidx=1").fetchone())
print("\nfield: total changes (exact, incl null<->value)")
for f in fields:
    n = con.sql(
        f"select count(*) from l where idx-pidx=1 and {f} is distinct from p_{f}"
    ).fetchone()[0]
    print(f"  {f:18}{n}")
print("\nchanges at layout boundaries (month: field counts)")
for mth in [
    "2022-03",
    "2022-04",
    "2024-02",
    "2024-03",
    "2026-06",
    "2026-07",
    "2025-11",
    "2022-12",
    "2023-01",
]:
    row = []
    for f in fields:
        n = con.sql(
            f"select count(*) from l where snapshot_month='{mth}' and idx-pidx=1 and {f} is distinct from p_{f}"
        ).fetchone()[0]
        if n > 50:
            row.append(f"{f}={n}")
    print(" ", mth, row)
print(
    "\nlat/lon tiny moves (<1e-4 deg) vs real:",
    con.sql(
        "select sum(case when abs(latitude-p_latitude)<1e-4 and abs(longitude-p_longitude)<1e-4 then 1 else 0 end), sum(case when abs(latitude-p_latitude)>=1e-4 or abs(longitude-p_longitude)>=1e-4 then 1 else 0 end) from l where idx-pidx=1 and (latitude is distinct from p_latitude or longitude is distinct from p_longitude) and latitude is not null and p_latitude is not null"
    ).fetchone(),
)
print("\n=== samples")


def sample(f, n=8, extra=""):
    print(f"-- {f}")
    for r in con.sql(
        f"select snapshot_month,p_{f},{f} from l where idx-pidx=1 and {f} is distinct from p_{f} {extra} order by random() limit {n}"
    ).fetchall():
        print("  ", r)


sample("licensee", 10)
sample("address", 8)
sample("postcode", 6)
sample("suburb", 6)
sample("max_capacity", 6)
sample("trading_as", 6)
print(
    "-- postcode change months:",
    con.sql(
        "select snapshot_month,count(*) from l where idx-pidx=1 and postcode is distinct from p_postcode group by 1 order by 2 desc limit 4"
    ).fetchall(),
)
print(
    "-- region change 2025-11:",
    con.sql(
        "select p_region,region,count(*) from l where snapshot_month='2025-11' and idx-pidx=1 and region is distinct from p_region group by 1,2 order by 3 desc limit 5"
    ).fetchall(),
)
print(
    "-- latlon kinds:",
    con.sql(
        "select case when latitude is null and p_latitude is not null then 'lost' when latitude is not null and p_latitude is null then 'gained' else 'moved' end k,count(*) from l where idx-pidx=1 and latitude is distinct from p_latitude group by 1"
    ).fetchall(),
)
print(
    "-- trading_hours changes top transitions:",
    con.sql(
        "select p_trading_hours,trading_hours,count(*) from l where idx-pidx=1 and trading_hours is distinct from p_trading_hours group by 1,2 order by 3 desc limit 6"
    ).fetchall(),
)
