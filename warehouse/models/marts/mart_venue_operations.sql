{{ config(materialized='view', schema='marts') }}

select o.operation_event_id,
    {{ analytics_key(["o.sailing_id"]) }} as sailing_key,
    {{ analytics_key(["s.ship_id"]) }} as ship_key,
    {{ analytics_key(["v.venue_id", "v.effective_from"]) }} as venue_key,
    to_char(o.operational_date, 'YYYY-MM-DD') as date_key,
    o.start_at, o.end_at, o.available_capacity, o.planned_capacity,
    o.wait_minutes, o.disruption_code, o.reservations_requested,
    o.reservations_fulfilled, o.lost_reservations
from {{ ref('int_venue_operations') }} as o
join {{ ref('stg_sailings') }} as s on o.sailing_id = s.sailing_id
join {{ ref('stg_venues') }} as v on o.venue_id = v.venue_id and s.ship_id = v.ship_id
    and o.operational_date >= v.effective_from
    and (o.operational_date < v.effective_to_exclusive or v.effective_to_exclusive is null)
