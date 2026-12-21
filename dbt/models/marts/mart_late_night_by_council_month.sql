-- Late-night counts by council. Level counts break in 2026-04 (publisher recode, see ADR-013).
select
    d.council,
    f.snapshot_month,
    count(*)                                         as active_licences,
    count(*) filter (where f.trades_after_11pm)      as late_night_trading_licences,
    count(*) filter (where c.is_late_night_licence)  as late_night_category_licences,
    f.snapshot_month >= date '2026-04-01'            as after_2026_04_recode
from {{ ref('stg_fact_licence_snapshot') }} f
join {{ ref('stg_dim_licence') }} d using (licence_key)
join {{ ref('stg_dim_category') }} c on c.category_key = d.category_key
group by d.council, f.snapshot_month
