select * from {{ ref('int_venue_operations') }}
where available_capacity < 0 or planned_capacity < 0 or wait_minutes < 0
    or reservations_requested < 0 or reservations_fulfilled < 0 or lost_reservations < 0
    or reservations_fulfilled > available_capacity
    or reservations_fulfilled + lost_reservations <> reservations_requested
    or start_at >= end_at
