-- The as-of join must not drop events: every opened/closed event appears in the intermediate model.
select e.event_key
from {{ ref('stg_fact_licence_event') }} e
left join {{ ref('int_event_suburb') }} i using (event_key)
where i.event_key is null
