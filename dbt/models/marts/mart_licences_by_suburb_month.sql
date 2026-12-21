-- Grain: suburb x observed snapshot month. Active licences, late-night, packaged liquor and capacity.
select
    s.suburb_key,
    f.snapshot_month,
    count(*)                                                        as active_licences,
    count(*) filter (where f.trades_after_11pm)                     as late_night_trading_licences,
    count(*) filter (where c.is_late_night_licence)                 as late_night_category_licences,
    count(*) filter (where c.category_group = 'Packaged liquor')    as packaged_liquor_licences,
    count(*) filter (where f.max_capacity is not null)              as licences_with_capacity,
    coalesce(sum(f.max_capacity), 0)                                as total_capacity
from {{ ref('stg_fact_licence_snapshot') }} f
join {{ ref('stg_dim_licence') }} d using (licence_key)
join {{ ref('stg_dim_category') }} c on c.category_key = d.category_key
join {{ ref('stg_dim_suburb') }} s on s.suburb_key = d.suburb_key
group by 1, 2
