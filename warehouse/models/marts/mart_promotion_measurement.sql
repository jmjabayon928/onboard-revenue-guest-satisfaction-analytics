{{ config(materialized='table', schema='marts', indexes=[{'columns': ['instance_id', 'evaluation_unit_id']}]) }}

-- Unit/component grain. All members survive even when no transaction matches.
-- Placebo periods are predeclared and never selected using revenue outcomes.
with instances as (
    select i.*, p.discount_rate,
        (i.operational_date::timestamp
            - i.local_utc_offset_minutes * interval '1 minute') at time zone 'UTC' as day_start
    from {{ ref('int_promotion_instances') }} i
    join {{ ref('stg_promotions') }} p using (promotion_id)
    where i.promotion_id in ('happy_hour', 'spa_port_day')
), members as (
    select m.instance_id, m.guest_id, m.guest_key, m.assignment_unit_id,
        m.arm, m.assignment_method, m.assigned_at, i.sailing_id, i.venue_id,
        i.promotion_id, i.operational_date, i.day_start
    from {{ ref('int_promotion_members') }} m
    join instances i using (instance_id)
), treated_windows as (
    select distinct i.sailing_id, i.venue_id, i.window_start_at, i.window_end_at
    from {{ ref('int_promotion_instances') }} i
    join {{ ref('int_promotion_members') }} m using (instance_id)
    where m.arm = 'treatment'
), regular as (
    select m.*, c.component_id, c.component_type, c.venue_id as measure_venue_id,
        c.start_at, c.end_at, m.operational_date as measure_date,
        true as period_available, false as whole_day
    from members m
    join {{ ref('int_promotion_components') }} c using (instance_id)
), bar_placebo as (
    select m.*, 'placebo'::text as component_id, 'placebo'::text as component_type,
        m.venue_id as measure_venue_id, m.day_start + interval '12 hours' as start_at,
        m.day_start + interval '14 hours' as end_at, m.operational_date as measure_date,
        not exists (
            select 1 from treated_windows w where w.sailing_id=m.sailing_id
                and w.venue_id=m.venue_id and w.window_start_at<m.day_start+interval '14 hours'
                and w.window_end_at>m.day_start+interval '12 hours'
        ) as period_available, false as whole_day
    from members m where m.promotion_id='happy_hour'
), spa_placebo as (
    select m.*, 'placebo'::text as component_id, 'placebo'::text as component_type,
        m.venue_id as measure_venue_id, d.start_at, d.end_at, d.operational_date as measure_date,
        d.operational_date is not null as period_available, true as whole_day
    from members m
    join {{ ref('int_guest_sailing') }} g on g.sailing_id=m.sailing_id and g.guest_id=m.guest_id
    left join lateral (
        select x.operational_date,
            (x.operational_date::timestamp
                - x.local_utc_offset_minutes*interval '1 minute') at time zone 'UTC' as start_at,
            ((x.operational_date+1)::timestamp
                - x.local_utc_offset_minutes*interval '1 minute') at time zone 'UTC' as end_at
        from {{ ref('stg_itinerary_days') }} x
        where x.sailing_id=m.sailing_id and x.day_type='sea' and x.eligible_cruise_day
            and x.operational_date<m.operational_date and g.eligible
            and x.operational_date>=g.eligible_from
            and x.operational_date<g.eligible_to_exclusive
            and not exists (
                select 1 from treated_windows w where w.sailing_id=x.sailing_id
                    and w.venue_id=m.venue_id
                    and w.window_start_at < (((x.operational_date+1)::timestamp
                        - x.local_utc_offset_minutes*interval '1 minute') at time zone 'UTC')
                    and w.window_end_at > ((x.operational_date::timestamp
                        - x.local_utc_offset_minutes*interval '1 minute') at time zone 'UTC')
            )
        order by x.operational_date desc limit 1
    ) d on true
    where m.promotion_id='spa_port_day'
), periods as (
    select * from regular union all select * from bar_placebo union all select * from spa_placebo
), guest_measure as (
    select p.instance_id, p.assignment_unit_id, p.guest_id, p.component_id,
        p.component_type, p.measure_date, p.start_at, p.end_at,
        p.period_available and not exists (
            select 1 from {{ ref('int_recognized_financial') }} u
            where u.sailing_id=p.sailing_id and u.venue_id=p.measure_venue_id
                and u.service_date=p.measure_date and u.service_at is null and not p.whole_day
        ) as measurement_complete,
        count(distinct f.sale_line_id) filter (
            where f.event_type='sale' and f.gross_sales>f.discount_amount
        ) as paid_purchases,
        count(distinct f.receipt_id) filter (
            where f.event_type='sale' and f.gross_sales>f.discount_amount
        ) as paid_receipts,
        coalesce(sum(f.quantity) filter (
            where f.event_type='sale' and f.gross_sales>f.discount_amount
        ),0) as paid_units,
        count(distinct f.sale_line_id) filter (
            where f.event_type='sale' and f.gross_sales>f.discount_amount and f.booking_value>0
        ) as paid_bookings,
        coalesce(sum(f.net_revenue),0)::numeric(18,2) as net_revenue,
        coalesce(sum(f.gross_sales) filter (where f.event_type='sale'),0) as gross_sales,
        coalesce(sum(f.discount_amount) filter (where f.event_type='sale'),0) as discounts,
        count(*) filter (where f.event_type='sale' and f.gross_sales>f.discount_amount
            and f.discount_amount>0) as discounted_sales,
        count(*) filter (where f.event_type='sale' and f.gross_sales>f.discount_amount
            and f.discount_amount>0
            and f.discount_amount<>round(f.gross_sales*i.discount_rate,2)) as off_rate_sales
    from periods p join instances i using (instance_id)
    left join {{ ref('int_recognized_financial') }} f
        on p.period_available and f.sailing_id=p.sailing_id and f.guest_id=p.guest_id
        and f.venue_id=p.measure_venue_id
        and ((p.whole_day and f.service_date=p.measure_date) or
            (not p.whole_day and f.service_at>=p.start_at and f.service_at<p.end_at))
    group by p.instance_id, p.assignment_unit_id, p.guest_id, p.component_id, p.component_type,
        p.measure_date, p.start_at, p.end_at, p.period_available, p.sailing_id,
        p.measure_venue_id, p.whole_day
), unit_measure as (
    select instance_id, assignment_unit_id as evaluation_unit_id, component_id, component_type,
        count(*) as eligible_guests, count(*) filter (where measurement_complete) as covered_guests,
        bool_and(measurement_complete) as measurement_complete,
        min(measure_date) as first_measure_date, max(measure_date) as last_measure_date,
        case when bool_and(measurement_complete) then sum(paid_purchases) end as paid_purchases,
        case when bool_and(measurement_complete) then sum(paid_receipts) end as paid_receipts,
        case when bool_and(measurement_complete) then sum(paid_units) end as paid_units,
        case when bool_and(measurement_complete) then sum(paid_bookings) end as paid_bookings,
        case when bool_and(measurement_complete) then sum(net_revenue) end::numeric(18,2)
            as net_revenue,
        case when bool_and(measurement_complete) then sum(gross_sales) end::numeric(18,2)
            as gross_sales,
        case when bool_and(measurement_complete) then sum(discounts) end::numeric(18,2)
            as discounts,
        case when bool_and(measurement_complete) then sum(discounted_sales) end as discounted_sales,
        case when bool_and(measurement_complete) then sum(off_rate_sales) end as off_rate_sales
    from guest_measure group by 1,2,3,4
), unit_identity as (
    select instance_id, assignment_unit_id, arm, assignment_method,
        case when count(*)=1 then min(guest_key) end as guest_key
    from members group by 1,2,3,4
), capacity as (
    select i.instance_id, count(o.operation_event_id) as operation_records,
        sum(o.available_capacity) as available_capacity, sum(o.planned_capacity) as planned_capacity,
        sum(o.reservations_requested) as reservations_requested,
        sum(o.reservations_fulfilled) as reservations_fulfilled,
        sum(o.lost_reservations) as lost_reservations,
        bool_and(o.available_capacity>=o.reservations_requested
            and o.lost_reservations=0) as capacity_adequate
    from instances i
    left join {{ ref('int_venue_operations') }} o on o.sailing_id=i.sailing_id
        and o.venue_id=i.venue_id and o.start_at>=i.window_start_at and o.end_at<=i.window_end_at
    where i.promotion_id='spa_port_day'
    group by i.instance_id
)
select u.*, a.arm, a.assignment_method, a.guest_key, i.assignment_unit,
    i.ship_key, i.sailing_key, i.promotion_key, i.campaign_key, i.promotion_id,
    i.itinerary_id, i.season_group, i.day_type, i.weekday, i.local_start_hour,
    i.operational_date, i.discount_rate as declared_discount_rate,
    case when i.promotion_id='happy_hour' and u.component_type='window'
        then i.window_start_at=i.day_start+interval '16 hours'
            and i.window_end_at=i.day_start+interval '18 hours'
        when i.promotion_id='happy_hour' and u.component_type='adjacent'
        then i.window_end_at=i.day_start+interval '18 hours'
            and i.evaluation_end_at=i.day_start+interval '20 hours'
        when i.promotion_id='spa_port_day' then i.day_type='port'
        else true end as design_window_valid,
    c.operation_records, c.available_capacity, c.planned_capacity,
    c.reservations_requested, c.reservations_fulfilled, c.lost_reservations,
    c.capacity_adequate
from unit_measure u
join unit_identity a on a.instance_id=u.instance_id and a.assignment_unit_id=u.evaluation_unit_id
join instances i using (instance_id)
left join capacity c using (instance_id)
