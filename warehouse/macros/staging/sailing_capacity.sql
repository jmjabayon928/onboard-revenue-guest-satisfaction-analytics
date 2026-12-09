{# Reject the impossible reported actual count, not an independently valid plan.
   Only completed sailings with a complete, unique, valid booking population
   can recover their actual count. No generator evidence or planned count
   is used to reconstruct actual occupancy. #}
{% macro sailing_capacity_source() %}
    with sailing_input as materialized ({{ typed_source('sailings') }}),
    booking_proof as (
        select s.sailing_id,
            count(*) as booking_rows,
            count(distinct g.guest_id) as unique_guests,
            count(*) filter (where g.booking_status = 'sailed') as sailed_guests,
            count(*) filter (where p.guest_id is null
                or g.booking_date::date > s.embark_date
                or g.booking_status not in ('sailed', 'cancelled', 'no_show')
                or g.cabin_category not in ('interior', 'oceanview', 'balcony', 'suite')
                or g.party_type not in ('solo', 'couple', 'family', 'group')
                or (g.booking_status = 'sailed' and (
                    g.eligible_from is null or g.eligible_to_exclusive is null
                    or g.eligible_from::date < s.embark_date
                    or g.eligible_to_exclusive::date > s.debark_date
                    or g.eligible_from::date >= g.eligible_to_exclusive::date))
                or (g.booking_status <> 'sailed' and (
                    g.eligible_from is not null or g.eligible_to_exclusive is not null))
            ) as invalid_bookings
        from sailing_input s
        join {{ ref('stg_ships') }} h on h.ship_id = s.ship_id
        join {{ source('raw', 'guest_sailings') }} g on g.sailing_id = s.sailing_id
        left join {{ ref('stg_guests') }} p on p.guest_id = g.guest_id
        where s.status = 'completed'
            and s.planned_guest_count between 0 and h.max_capacity
            and (s.actual_guest_count < 0 or s.actual_guest_count > h.max_capacity)
        group by s.sailing_id
    ),
    assessed as (
        select s.*, coalesce(
            s.status = 'completed'
            and s.planned_guest_count between 0 and h.max_capacity
            and (s.actual_guest_count < 0 or s.actual_guest_count > h.max_capacity)
            and b.booking_rows = b.unique_guests and b.invalid_bookings = 0
            and b.sailed_guests between 1 and h.max_capacity, false
        ) as capacity_recovered,
            b.booking_rows, b.unique_guests, b.sailed_guests, b.invalid_bookings
        from sailing_input s
        left join {{ ref('stg_ships') }} h on h.ship_id = s.ship_id
        left join booking_proof b on b.sailing_id = s.sailing_id
    )
    select sailing_id, ship_id, itinerary_id, embark_date, debark_date,
        planned_guest_count,
        case when capacity_recovered then sailed_guests::integer
            else actual_guest_count end as actual_guest_count,
        status, source_system, batch_id, source_row_number, schema_version,
        embark_at, debark_at, capacity_recovered,
        jsonb_build_object('reported_actual_guest_count', actual_guest_count,
            'booking_rows', booking_rows, 'unique_guests', unique_guests,
            'sailed_guests', sailed_guests, 'invalid_bookings', invalid_bookings)
            as capacity_diagnostics
    from assessed
{% endmacro %}
