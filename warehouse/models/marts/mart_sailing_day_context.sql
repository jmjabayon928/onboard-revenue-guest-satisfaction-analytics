{{ config(materialized='view', schema='marts') }}

select {{ analytics_key(['d.sailing_id']) }} as sailing_key,
    {{ analytics_key(['s.ship_id']) }} as ship_key,
    {{ analytics_key(['s.itinerary_id']) }} as itinerary_key,
    to_char(d.operational_date, 'YYYY-MM-DD') as date_key,
    d.operational_date, d.day_type, d.day_number, d.port,
    d.local_utc_offset_minutes, d.eligible_cruise_day,
    s.planned_guest_count, s.actual_guest_count, s.status as sailing_status
from {{ ref('stg_itinerary_days') }} as d
join {{ ref('stg_sailings') }} as s on d.sailing_id = s.sailing_id
