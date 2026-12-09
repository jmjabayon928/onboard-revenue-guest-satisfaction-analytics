with days as (
    select sailing_id, count(*) as day_count,
        count(*) filter (where eligible_cruise_day) as eligible_days,
        min(operational_date) as first_day, max(operational_date) as last_day
    from {{ ref('stg_itinerary_days') }} group by sailing_id
), sailed as (
    select sailing_id, count(*) filter (where booking_status = 'sailed') as actual_guests
    from {{ ref('stg_guest_sailings') }} group by sailing_id
)
select s.sailing_id
from {{ ref('stg_sailings') }} as s
left join days as d using (sailing_id)
left join sailed as g using (sailing_id)
where d.day_count is distinct from (s.debark_date - s.embark_date + 1)
    or d.eligible_days is distinct from (s.debark_date - s.embark_date)
    or d.first_day is distinct from s.embark_date or d.last_day is distinct from s.debark_date
    or s.actual_guest_count is distinct from coalesce(g.actual_guests, 0)
