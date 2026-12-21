-- Attach to every event the licence version in force at the event month (the closed event gets the
-- last version held), so events can be counted by suburb and category.
select
    e.event_key, e.licence_num, e.event_type, e.event_month, e.is_reopen, e.left_censored,
    e.is_reissue_wave, e.in_event_wave, e.month_uncertain, e.category,
    d.suburb_key, d.trades_after_11pm, d.council
from {{ ref('stg_fact_licence_event') }} e
asof join {{ ref('stg_dim_licence') }} d
    on e.licence_num = d.licence_num and e.event_month >= d.valid_from
