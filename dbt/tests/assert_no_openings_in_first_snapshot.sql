-- The left-censored 2022-01 cohort must never be counted as new openings.
select * from {{ ref('mart_net_openings_by_suburb_month') }}
where month = date '2022-01-01' and opened_new > 0
