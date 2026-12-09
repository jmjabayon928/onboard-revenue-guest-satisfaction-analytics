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
), unknown_hours as (
    -- Missing service time is venue/day evidence, independent of guest.
    select distinct sailing_id, venue_id, service_date, true as missing_hour
    from {{ ref('int_recognized_financial') }}
    where service_at is null
), timed_definitions as (
    -- Define the period inventory before expanding eligible members.
    select i.instance_id, i.sailing_id, c.component_id, c.component_type,
        c.venue_id as measure_venue_id, c.start_at, c.end_at,
        i.operational_date as measure_date, i.discount_rate,
        null::boolean as period_untreated
    from instances i
    join {{ ref('int_promotion_components') }} c using (instance_id)
    union all
    select i.instance_id, i.sailing_id, 'placebo'::text, 'placebo'::text,
        i.venue_id, d.start_at, d.end_at, i.operational_date, i.discount_rate, d.untreated
    from instances i
    join bar_candidates d using (instance_id)
), timed_periods as materialized (
    select d.*, u.missing_hour is null as hours_complete
    from timed_definitions d
    left join unknown_hours u on u.sailing_id=d.sailing_id
        and u.venue_id=d.measure_venue_id and u.service_date=d.measure_date
), timed_population as (
    select d.instance_id, m.assignment_unit_id, d.component_id, d.component_type,
        m.arm, m.assignment_method, m.guest_key, d.measure_date,
        d.hours_complete and (d.component_type<>'placebo'
            or (d.period_untreated and coalesce(d.end_at<=m.assigned_at,false)))
            as measurement_complete,
        case when d.component_type='placebo' then coalesce(d.end_at<=m.assigned_at,false)
            end as placebo_preassignment_complete,
        d.period_untreated as placebo_untreated_complete
    from timed_periods d
    join {{ ref('int_promotion_members') }} m using (instance_id)
), spa_member_date as (
    -- Retain the member identity in the grouped selection, rather than joining
    -- a large aggregate back to all members. Left joins preserve missing days.
    select m.instance_id, m.guest_id, m.guest_key, m.assignment_unit_id,
        m.arm, m.assignment_method, m.assigned_at, i.sailing_id, i.venue_id,
        max(d.operational_date) as measure_date
    from instances i
    join {{ ref('int_promotion_members') }} m using (instance_id)
    left join {{ ref('int_guest_sailing') }} g on g.sailing_id=i.sailing_id
        and g.guest_id=m.guest_id
    left join spa_candidates d on d.instance_id=i.instance_id
        and g.eligible and d.operational_date>=g.eligible_from
        and d.operational_date<g.eligible_to_exclusive and d.end_at<=m.assigned_at
    where i.effect_code='E5'
    group by m.instance_id, m.guest_id, m.guest_key, m.assignment_unit_id,
        m.arm, m.assignment_method, m.assigned_at, i.sailing_id, i.venue_id
), spa_population as materialized (
    select m.instance_id, m.assignment_unit_id, 'placebo'::text as component_id,
        'placebo'::text as component_type, m.arm, m.assignment_method, m.guest_key,
        m.measure_date, d.operational_date is not null as measurement_complete,
        coalesce(d.end_at<=m.assigned_at,false) as placebo_preassignment_complete,
        d.operational_date is not null as placebo_untreated_complete,
        m.sailing_id, m.guest_id, m.venue_id
    from spa_member_date m
    left join spa_candidates d on d.instance_id=m.instance_id
        and d.operational_date=m.measure_date
), population as (
    select * from timed_population
    union all
    select instance_id, assignment_unit_id, component_id, component_type,
        arm, assignment_method, guest_key, measure_date, measurement_complete,
        placebo_preassignment_complete, placebo_untreated_complete
    from spa_population
), population_rollup as (
    -- Each component has exactly one population row per eligible member.
    -- Arm and method are attributes of the source (instance, assignment unit).
    select instance_id, assignment_unit_id, component_id, component_type,
        count(*) as eligible_guests,
        count(*) filter (where measurement_complete) as covered_guests,
        bool_and(measurement_complete) as measurement_complete,
        bool_and(placebo_preassignment_complete) as placebo_preassignment_complete,
        bool_and(placebo_untreated_complete) as placebo_untreated_complete,
        min(measure_date) as first_measure_date, max(measure_date) as last_measure_date,
        min(arm) as arm, min(assignment_method) as assignment_method,
        case when count(*)=1 then min(guest_key) end as guest_key
    from population
    group by 1,2,3,4
), redemption_links as (
    select distinct r.instance_id, r.sailing_id, r.guest_id, r.sale_line_id
    from {{ ref('stg_promotion_redemptions') }} r
    join instances i on i.instance_id=r.instance_id
    where r.redeemed_at>=i.window_start_at and r.redeemed_at<i.window_end_at
        and {{ utc_date('r.redeemed_at') }} <= {{ cutoff_date() }}
), timed_financial as materialized (
    -- Match events to the small timed-period inventory first. This barrier
    -- prevents a guest-expanded, disjunctive financial nested-loop probe.
    -- Keep only fields required by the membership lookup and unit aggregates.
    select d.instance_id, d.sailing_id, d.component_id, d.component_type,
        d.end_at, d.discount_rate, f.guest_id, f.event_type, f.sale_line_id,
        f.receipt_id, f.quantity, f.gross_sales, f.discount_amount, f.net_revenue,
        f.purchase_at is not null as has_purchase_at
    from timed_periods d
    join {{ ref('int_recognized_financial') }} f on f.sailing_id=d.sailing_id
        and f.venue_id=d.measure_venue_id
        and f.service_at>=d.start_at and f.service_at<d.end_at
    where d.hours_complete and (d.component_type<>'placebo' or d.period_untreated)
), timed_events as (
    -- The base members relation has an (instance_id, guest_id) index.
    select f.instance_id, m.assignment_unit_id, f.component_id, f.component_type,
        f.event_type, f.sale_line_id, f.receipt_id, f.quantity, f.gross_sales,
        f.discount_amount, f.net_revenue, f.has_purchase_at,
        f.event_type='sale' and f.gross_sales>f.discount_amount
            and r.sale_line_id is not null as discounted_sale,
        f.event_type='sale' and f.gross_sales>f.discount_amount
            and r.sale_line_id is not null
            and f.discount_amount<>round(f.gross_sales*f.discount_rate,2) as off_rate_sale
    from timed_financial f
    join {{ ref('int_promotion_members') }} m on m.instance_id=f.instance_id
        and m.guest_id=f.guest_id
    left join redemption_links r on f.component_type='window'
        and r.instance_id=f.instance_id and r.sailing_id=f.sailing_id
        and r.guest_id=f.guest_id and r.sale_line_id=f.sale_line_id
    where f.component_type<>'placebo' or coalesce(f.end_at<=m.assigned_at,false)
), whole_day_events as (
    -- Spa placebo has date attribution, including events with unknown hours.
    -- The existing financial index's sailing/guest/venue prefix bounds each
    -- lookup; no time/date OR predicate and no unrelated member-day expansion.
    select p.instance_id, p.assignment_unit_id, p.component_id, p.component_type,
        f.event_type, f.sale_line_id, f.receipt_id, f.quantity, f.gross_sales,
        f.discount_amount, f.net_revenue, f.purchase_at is not null as has_purchase_at,
        false as discounted_sale, false as off_rate_sale
    from spa_population p
    join {{ ref('int_recognized_financial') }} f on f.sailing_id=p.sailing_id
        and f.guest_id=p.guest_id and f.venue_id=p.venue_id
        and f.service_date=p.measure_date
    where p.measurement_complete
), events as (
    select * from timed_events
    union all
    select * from whole_day_events
), contributions as (
    -- One compact population summary per unit/component plus matched events.
    -- Union, not join: no many-to-many merge on instance_id can occur between
    -- the population and financial aggregates. Null fields are noncontributing.
    select p.*, null::text as event_type, null::text as sale_line_id,
        null::text as receipt_id, null::numeric as quantity,
        null::numeric as gross_sales, null::numeric as discount_amount,
        null::numeric as net_revenue, null::boolean as has_purchase_at,
        null::boolean as discounted_sale, null::boolean as off_rate_sale
    from population_rollup p
    union all
    select e.instance_id, e.assignment_unit_id, e.component_id, e.component_type,
        null::bigint, null::bigint, null::boolean, null::boolean, null::boolean,
        null::date, null::date, null::text, null::text, null::text,
        e.event_type, e.sale_line_id, e.receipt_id, e.quantity, e.gross_sales,
        e.discount_amount, e.net_revenue, e.has_purchase_at, e.discounted_sale, e.off_rate_sale
    from events e
), unit_totals as (
    -- The full unit/component identity is the grouping key. Receipt and sale
    -- deduplication remain at this grain, never summed from per-guest counts.
    select instance_id, assignment_unit_id as evaluation_unit_id, component_id, component_type,
        max(eligible_guests) as eligible_guests, max(covered_guests) as covered_guests,
        bool_and(measurement_complete) as measurement_complete,
        bool_and(placebo_preassignment_complete) as placebo_preassignment_complete,
        bool_and(placebo_untreated_complete) as placebo_untreated_complete,
        min(first_measure_date) as first_measure_date, max(last_measure_date) as last_measure_date,
        min(arm) as arm, min(assignment_method) as assignment_method, min(guest_key) as guest_key,
        count(distinct sale_line_id) filter (
            where event_type='sale' and gross_sales>discount_amount
        ) as paid_purchases,
        count(distinct receipt_id) filter (
            where event_type='sale' and gross_sales>discount_amount
        ) as paid_receipts,
        trim_scale(coalesce(sum(quantity) filter (
            where event_type='sale' and gross_sales>discount_amount
        ),0::numeric)) as paid_units,
        count(distinct sale_line_id) filter (
            where event_type='sale' and gross_sales>discount_amount and has_purchase_at
        ) as paid_bookings,
        coalesce(sum(net_revenue),0)::numeric(18,2) as net_revenue,
        coalesce(sum(gross_sales) filter (where event_type='sale'),0) as gross_sales,
        coalesce(sum(discount_amount) filter (where event_type='sale'),0) as discounts,
        count(*) filter (where discounted_sale) as discounted_sales,
        count(*) filter (where off_rate_sale) as off_rate_sales
    from contributions
    group by 1,2,3,4
), unit_measure as (
    select instance_id, evaluation_unit_id, component_id, component_type,
        eligible_guests, covered_guests, measurement_complete,
        placebo_preassignment_complete, placebo_untreated_complete,
        first_measure_date, last_measure_date,
        case when measurement_complete then paid_purchases end as paid_purchases,
        case when measurement_complete then paid_receipts end as paid_receipts,
        case when measurement_complete then paid_units end as paid_units,
        case when measurement_complete then paid_bookings end as paid_bookings,
        case when measurement_complete then net_revenue end::numeric(18,2) as net_revenue,
        case when measurement_complete then gross_sales end::numeric(18,2) as gross_sales,
        case when measurement_complete then discounts end::numeric(18,2) as discounts,
        case when measurement_complete then discounted_sales end as discounted_sales,
        case when measurement_complete then off_rate_sales end as off_rate_sales,
        arm, assignment_method, guest_key
    from unit_totals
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
select u.*, i.assignment_unit,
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
join instances i on i.instance_id=u.instance_id
left join capacity c on c.instance_id=u.instance_id
