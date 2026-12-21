-- Grain: suburb x month. The 2022-01 cohort (left_censored) is excluded from openings.
-- "opened_new" excludes reopenings and the 2022-11 Limited -> Remote Seller's re-issue wave.
select
    suburb_key,
    event_month                                                                  as month,
    count(*) filter (where event_type = 'opened' and not left_censored
                       and not is_reopen and not is_reissue_wave)                as opened_new,
    count(*) filter (where event_type = 'opened' and is_reopen)                  as reopened,
    count(*) filter (where event_type = 'closed' and not is_reissue_wave)        as closed,
    count(*) filter (where event_type = 'opened' and not left_censored
                       and not is_reopen and not is_reissue_wave)
      - count(*) filter (where event_type = 'closed' and not is_reissue_wave)    as net_new_minus_closed,
    count(*) filter (where event_type = 'opened' and not left_censored and not is_reopen
                       and not is_reissue_wave and trades_after_11pm)            as opened_new_late_night,
    bool_or(in_event_wave)                                                       as month_has_wave_events
from {{ ref('int_event_suburb') }}
where event_type in ('opened', 'closed')
group by 1, 2
