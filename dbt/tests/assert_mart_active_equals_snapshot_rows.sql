-- Every snapshot row must land in exactly one suburb/month cell.
select (select sum(active_licences) from {{ ref('mart_licences_by_suburb_month') }}) as in_mart,
       (select count(*) from {{ ref('stg_fact_licence_snapshot') }}) as in_fact
where in_mart <> in_fact
