{{ config(materialized='table', schema='marts', indexes=[{'columns': ['instance_id', 'evaluation_unit_id']}]) }}

-- Unit/component grain. All members survive even when no transaction matches.
-- Placebo periods are predeclared and never selected using revenue outcomes.
with instances as (
    select i.*, p.discount_rate,
        case when i.promotion_id='happy_hour' then 'E4' else 'E5' end as effect_code,
        (i.operational_date::timestamp
            - i.local_utc_offset_minutes * interval '1 minute') at time zone 'UTC' as day_start
    from {{ ref('int_promotion_instances') }} i
    join {{ ref('stg_promotions') }} p using (promotion_id)
    join {{ ref('stg_venues') }} v on v.venue_id=i.venue_id and v.ship_id=i.ship_id
        and i.operational_date>=v.effective_from
        and (v.effective_to_exclusive is null or i.operational_date<v.effective_to_exclusive)
    where i.promotion_id='happy_hour' or v.revenue_center='Spa'
), members as (
    select m.instance_id, m.guest_id, m.guest_key, m.assignment_unit_id,
        m.arm, m.assignment_method, m.assigned_at, i.sailing_id, i.venue_id,
        i.promotion_id, i.effect_code, i.operational_date, i.day_start
    from {{ ref('int_promotion_members') }} m
    join instances i using (instance_id)
), treated_instances as (
    select distinct instance_id
    from {{ ref('int_promotion_members') }}
    where arm = 'treatment'
), treated_periods as (
    -- Include declared treatment windows and known displacement components.
    -- A null venue is conservatively treated as a sailing-wide restriction.
    select i.sailing_id, i.venue_id, i.window_start_at as start_at, i.window_end_at as end_at
    from {{ ref('int_promotion_instances') }} i
    join treated_instances t using (instance_id)
    union
    select c.sailing_id, c.venue_id, c.start_at, c.end_at
    from {{ ref('int_promotion_components') }} c
    join treated_instances t using (instance_id)
), treatment_ranges as (
    select sailing_id, venue_id, range_agg(tstzrange(start_at, end_at, '[)')) as periods
    from treated_periods
    group by 1,2
), regular as (
    select m.*, c.component_id, c.component_type, c.venue_id as measure_venue_id,
        c.start_at, c.end_at, m.operational_date as measure_date,
        true as period_available, false as whole_day, null::boolean as period_untreated
    from members m
    join {{ ref('int_promotion_components') }} c using (instance_id)
), bar_candidates as (
    -- Compute the same fixed noon window once per instance, not per guest.
    select i.instance_id, i.day_start + interval '12 hours' as start_at,
        i.day_start + interval '14 hours' as end_at,
        not (coalesce(v.periods && tstzrange(i.day_start+interval '12 hours',
            i.day_start+interval '14 hours','[)'), false)
            or coalesce(s.periods && tstzrange(i.day_start+interval '12 hours',
            i.day_start+interval '14 hours','[)'), false)) as untreated
    from instances i
    left join treatment_ranges v on v.sailing_id=i.sailing_id and v.venue_id=i.venue_id
    left join treatment_ranges s on s.sailing_id=i.sailing_id and s.venue_id is null
    where i.effect_code='E4'
), bar_placebo as (
    select m.*, 'placebo'::text as component_id, 'placebo'::text as component_type,
        m.venue_id as measure_venue_id, d.start_at, d.end_at, m.operational_date as measure_date,
        d.untreated and coalesce(d.end_at<=m.assigned_at, false) as period_available,
        false as whole_day, d.untreated as period_untreated
    from members m join bar_candidates d using (instance_id)
), sea_days as (
    select sailing_id, operational_date,
        (operational_date::timestamp
            - local_utc_offset_minutes*interval '1 minute') at time zone 'UTC' as start_at,
        ((operational_date+1)::timestamp
            - local_utc_offset_minutes*interval '1 minute') at time zone 'UTC' as end_at
    from {{ ref('stg_itinerary_days') }}
    where day_type='sea' and eligible_cruise_day and local_utc_offset_minutes is not null
), spa_candidates as (
    -- Filter treatment overlap at instance/day grain before expanding to members.
    select i.instance_id, d.operational_date, d.start_at, d.end_at
    from instances i
    join sea_days d on d.sailing_id=i.sailing_id and d.operational_date<i.operational_date
    join {{ ref('stg_venues') }} venue on venue.venue_id=i.venue_id and venue.ship_id=i.ship_id
        and venue.revenue_center='Spa' and d.operational_date>=venue.effective_from
        and (venue.effective_to_exclusive is null or d.operational_date<venue.effective_to_exclusive)
    left join treatment_ranges v on v.sailing_id=i.sailing_id and v.venue_id=i.venue_id
    left join treatment_ranges s on s.sailing_id=i.sailing_id and s.venue_id is null
    where i.effect_code='E5'
        and not coalesce(v.periods && tstzrange(d.start_at,d.end_at,'[)'), false)
        and not coalesce(s.periods && tstzrange(d.start_at,d.end_at,'[)'), false)
), spa_member_date as (
    -- One set-based grouped maximum per eligible member. The complete day
    -- must precede that member's own assignment; no outcome selects the day.
    select m.instance_id, m.guest_id, max(d.operational_date) as measure_date
    from members m
    join {{ ref('int_guest_sailing') }} g on g.sailing_id=m.sailing_id and g.guest_id=m.guest_id
    join spa_candidates d on d.instance_id=m.instance_id
        and d.operational_date>=g.eligible_from and d.operational_date<g.eligible_to_exclusive
        and d.end_at<=m.assigned_at
    where m.effect_code='E5' and g.eligible
    group by 1,2
), spa_placebo as (
    select m.*, 'placebo'::text as component_id, 'placebo'::text as component_type,
        m.venue_id as measure_venue_id, d.start_at, d.end_at, d.operational_date as measure_date,
        d.operational_date is not null as period_available, true as whole_day,
        d.operational_date is not null as period_untreated
    from members m
    left join spa_member_date x on x.instance_id=m.instance_id and x.guest_id=m.guest_id
    left join spa_candidates d on d.instance_id=x.instance_id and d.operational_date=x.measure_date
    where m.effect_code='E5'
), periods as (
    select * from regular union all select * from bar_placebo union all select * from spa_placebo
), unknown_hours as (
    -- Preaggregate missing-hour evidence once at sailing/venue/service-day grain.
    select distinct sailing_id, venue_id, service_date, true as missing_hour
    from {{ ref('int_recognized_financial') }}
    where service_at is null
), coverage as (
    select p.*,
        p.period_available and (p.whole_day or u.missing_hour is null) as measurement_complete
    from periods p
    left join unknown_hours u on u.sailing_id=p.sailing_id and u.venue_id=p.measure_venue_id
        and u.service_date=p.measure_date and not p.whole_day
), unit_coverage as (
    select instance_id, assignment_unit_id, component_id, component_type,
        count(*) as eligible_guests, count(*) filter (where measurement_complete) as covered_guests,
        bool_and(measurement_complete) as measurement_complete,
        bool_and(coalesce(end_at<=assigned_at,false))
            filter (where component_type='placebo') as placebo_preassignment_complete,
        bool_and(coalesce(period_untreated,false))
            filter (where component_type='placebo') as placebo_untreated_complete,
        min(measure_date) as first_measure_date, max(measure_date) as last_measure_date
    from coverage group by 1,2,3,4
), redemption_links as (
    select distinct r.instance_id, r.sailing_id, r.guest_id, r.sale_line_id
    from {{ ref('stg_promotion_redemptions') }} r
    join instances i on i.instance_id=r.instance_id
    where r.redeemed_at>=i.window_start_at and r.redeemed_at<i.window_end_at
        and {{ utc_date('r.redeemed_at') }} <= {{ cutoff_date() }}
), amounts as (
    select p.instance_id, p.assignment_unit_id, p.component_id,
        count(distinct f.sale_line_id) filter (
            where f.event_type='sale' and f.gross_sales>f.discount_amount
        ) as paid_purchases,
        count(distinct f.receipt_id) filter (
            where f.event_type='sale' and f.gross_sales>f.discount_amount
        ) as paid_receipts,
        -- Quantity is exact numeric, not a monetary amount or an integer count.
        -- Normalize trailing decimal zeros without rounding fractional units.
        trim_scale(coalesce(sum(f.quantity) filter (
            where f.event_type='sale' and f.gross_sales>f.discount_amount
        ),0::numeric)) as paid_units,
        -- Booking value is optional informational data, not a paid-booking gate.
        count(distinct f.sale_line_id) filter (
            where f.event_type='sale' and f.gross_sales>f.discount_amount
                and f.purchase_at is not null
        ) as paid_bookings,
        coalesce(sum(f.net_revenue),0)::numeric(18,2) as net_revenue,
        coalesce(sum(f.gross_sales) filter (where f.event_type='sale'),0) as gross_sales,
        coalesce(sum(f.discount_amount) filter (where f.event_type='sale'),0) as discounts,
        -- Redemption evidence is for discount verification only, never a
        -- condition on the paid-booking or revenue outcomes above.
        count(*) filter (where f.event_type='sale' and f.gross_sales>f.discount_amount
            and r.sale_line_id is not null and p.component_type='window') as discounted_sales,
        count(*) filter (where f.event_type='sale' and f.gross_sales>f.discount_amount
            and r.sale_line_id is not null and p.component_type='window'
            and f.discount_amount<>round(f.gross_sales*i.discount_rate,2)) as off_rate_sales
    from coverage p join instances i using (instance_id)
    left join {{ ref('int_recognized_financial') }} f
        on p.measurement_complete and f.sailing_id=p.sailing_id and f.guest_id=p.guest_id
        and f.venue_id=p.measure_venue_id
        and ((p.whole_day and f.service_date=p.measure_date) or
            (not p.whole_day and f.service_at>=p.start_at and f.service_at<p.end_at))
    left join redemption_links r on r.instance_id=p.instance_id and r.sailing_id=p.sailing_id
        and r.guest_id=p.guest_id and r.sale_line_id=f.sale_line_id
    group by p.instance_id, p.assignment_unit_id, p.component_id
), unit_measure as (
    select u.instance_id, u.assignment_unit_id as evaluation_unit_id,
        u.component_id, u.component_type, u.eligible_guests, u.covered_guests,
        u.measurement_complete, u.placebo_preassignment_complete, u.placebo_untreated_complete,
        u.first_measure_date, u.last_measure_date,
        case when u.measurement_complete then a.paid_purchases end as paid_purchases,
        case when u.measurement_complete then a.paid_receipts end as paid_receipts,
        case when u.measurement_complete then a.paid_units end as paid_units,
        case when u.measurement_complete then a.paid_bookings end as paid_bookings,
        case when u.measurement_complete then a.net_revenue end::numeric(18,2) as net_revenue,
        case when u.measurement_complete then a.gross_sales end::numeric(18,2) as gross_sales,
        case when u.measurement_complete then a.discounts end::numeric(18,2) as discounts,
        case when u.measurement_complete then a.discounted_sales end as discounted_sales,
        case when u.measurement_complete then a.off_rate_sales end as off_rate_sales
    from unit_coverage u join amounts a using (instance_id, assignment_unit_id, component_id)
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
        case when (range_agg(tstzrange(o.start_at,o.end_at,'[)'))
            filter (where o.operation_event_id is not null)) @> tstzrange(i.window_start_at,i.window_end_at,'[)')
            then bool_and(o.available_capacity>=o.reservations_requested
                and o.available_capacity>0 and o.lost_reservations=0)
        end as capacity_adequate
    from instances i
    left join {{ ref('int_venue_operations') }} o on o.sailing_id=i.sailing_id
        and o.venue_id=i.venue_id and o.start_at<i.window_end_at and o.end_at>i.window_start_at
    where i.effect_code='E5'
    group by i.instance_id,i.window_start_at,i.window_end_at
)
select u.*, a.arm, a.assignment_method, a.guest_key, i.assignment_unit,
    i.ship_key, i.sailing_key, i.promotion_key, i.campaign_key, i.promotion_id, i.effect_code,
    i.itinerary_id, i.season_group, i.day_type, i.weekday, i.local_start_hour,
    i.operational_date, i.discount_rate as declared_discount_rate,
    case when i.promotion_id='happy_hour' and u.component_type='window'
        then i.window_start_at=i.day_start+interval '16 hours'
            and i.window_end_at=i.day_start+interval '18 hours'
        when i.promotion_id='happy_hour' and u.component_type='adjacent'
        then i.window_end_at=i.day_start+interval '18 hours'
            and i.evaluation_end_at=i.day_start+interval '20 hours'
        when i.effect_code='E5' then i.day_type='port'
        else true end as design_window_valid,
    c.operation_records, c.available_capacity, c.planned_capacity,
    c.reservations_requested, c.reservations_fulfilled, c.lost_reservations,
    c.capacity_adequate
from unit_measure u
join unit_identity a on a.instance_id=u.instance_id and a.assignment_unit_id=u.evaluation_unit_id
join instances i on i.instance_id=u.instance_id
left join capacity c on c.instance_id=u.instance_id
