with expected as (
    select
        {{ analytics_key(['g.guest_id']) }} as guest_key,
        {{ analytics_key(['g.sailing_id']) }} as sailing_key,
        to_char(d.operational_date, 'YYYY-MM-DD') as date_key
    from {{ ref('stg_guest_sailings') }} as g
    join {{ ref('stg_itinerary_days') }} as d on g.sailing_id = d.sailing_id
    where g.booking_status = 'sailed' and d.eligible_cruise_day
        and d.day_type <> 'debark' and d.operational_date >= g.eligible_from
        and d.operational_date < g.eligible_to_exclusive
        and d.operational_date <= {{ cutoff_date() }}
), actual as (
    select guest_key, sailing_key, date_key
    from {{ ref('fct_guest_cruise_day') }} where eligible_pcd
), difference as (
    (select * from expected except all select * from actual)
    union all
    (select * from actual except all select * from expected)
)
select * from difference
