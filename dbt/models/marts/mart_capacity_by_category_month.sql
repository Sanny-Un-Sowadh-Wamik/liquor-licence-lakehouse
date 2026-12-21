select
    c.category, c.category_group, f.snapshot_month,
    count(*)                              as active_licences,
    count(f.max_capacity)                 as licences_with_capacity,
    coalesce(sum(f.max_capacity), 0)      as total_capacity
from {{ ref('stg_fact_licence_snapshot') }} f
join {{ ref('stg_dim_licence') }} d using (licence_key)
join {{ ref('stg_dim_category') }} c on c.category_key = d.category_key
group by 1, 2, 3
