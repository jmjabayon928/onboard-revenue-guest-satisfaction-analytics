with schedule as (
    select s.sailing_id, s.embark_date, s.debark_date, s.actual_guest_count,
        s.planned_guest_count, p.max_capacity, count(d.operational_date) as days
    from {{ ref('stg_sailings') }} s
    join {{ ref('stg_ships') }} p on p.ship_id = s.ship_id
    left join {{ ref('stg_itinerary_days') }} d on d.sailing_id = s.sailing_id
    group by s.sailing_id, s.embark_date, s.debark_date, s.actual_guest_count,
        s.planned_guest_count, p.max_capacity
)
select sailing_id as identity, 'sailing capacity or missing itinerary day' as reason
from schedule
where greatest(actual_guest_count, planned_guest_count) > max_capacity
    or least(actual_guest_count, planned_guest_count) < 0
    or days <> debark_date - embark_date + 1
union all
select operation_event_id, 'impossible reservation capacity'
from {{ ref('stg_venue_operational_events') }}
where least(available_capacity, planned_capacity, reservations_requested,
    reservations_fulfilled, lost_reservations, wait_minutes) < 0
    or reservations_fulfilled > least(available_capacity, reservations_requested)
    or lost_reservations <> reservations_requested - reservations_fulfilled
union all
select response_id, 'invalid survey score or arrival'
from {{ ref('stg_surveys') }} r
join {{ ref('stg_sailings') }} s on s.sailing_id = r.sailing_id
where recommendation_score not between 0 and 10 or overall_csat not between 1 and 5
    or received_at < s.debark_at
union all
select response_id, 'invalid venue score'
from {{ ref('stg_venue_ratings') }}
where csat not between 1 and 5
