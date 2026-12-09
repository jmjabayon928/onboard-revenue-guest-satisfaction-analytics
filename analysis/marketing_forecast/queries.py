"""Only published, read-only warehouse relations are used."""

FUNNEL = """
select e.*, l.campaign_channel
from marts.fct_campaign_exposure e
join marts.mart_promotion_labels l using (promotion_key, campaign_key)
"""
OBSERVATIONS = """
with guest_units as (
    select instance_id, assignment_unit_id, min(guest_key) as guest_key
    from marts.fct_campaign_exposure where assignment_unit='guest'
    group by 1,2 having count(distinct guest_key)=1
)
select o.*, g.guest_key
from marts.mart_promotion_assignment_observations o
left join guest_units g on g.instance_id=o.instance_id
    and g.assignment_unit_id=o.evaluation_unit_id
"""
COMPONENTS = "select * from marts.fct_promotion_evaluation"
STATUS = "select * from marts.mart_promotion_comparison_status"
LABELS = """
select p.promotion_key, p.promotion_id, l.offer_name, l.campaign_channel
from marts.dim_promotion p join marts.mart_promotion_labels l using (promotion_key)
"""
# Restrict to fully observed calendar months at the fleet boundaries. PCD is
# aggregated independently of financial events, avoiding fact-to-fact fanout.
DAYS = """
with bounds as (
    select min(date_key::date) lo, max(date_key::date) hi from marts.fct_sailing_day
), monthly as (
    select ship_key, date_trunc('month', date_key::date)::date AS month,
           sum(pcd) pcd, sum(apcd) apcd
    from marts.fct_sailing_day
    group by 1, 2
)
select m.* from monthly m cross join bounds b
where m.month >= b.lo and m.month + interval '1 month' - interval '1 day' <= b.hi
order by ship_key, month
"""
EVENTS = """
select ship_key, month, available_month, net_revenue
from marts.mart_financial_recognition_vintage
order by ship_key, month, available_month
"""


# A prior eligible operational day must end before assignment. The placebo
# measures all-venue prior-day spend, not an exact venue-time pretrend.
PLACEBO = """
with instance_day as (
    select distinct instance_id, operational_date
    from marts.mart_promotion_assignment_observations
), eligible as (
    select e.instance_id, e.assignment_unit_id, e.guest_key, e.sailing_key,
           g.date_key, e.assigned_at
    from marts.fct_campaign_exposure e
    join instance_day i using (instance_id)
    join marts.fct_guest_cruise_day g on g.guest_key=e.guest_key
       and g.sailing_key=e.sailing_key and g.date_key=(i.operational_date-1)::text
    join marts.mart_sailing_day_context d on d.sailing_key=e.sailing_key
       and d.operational_date=i.operational_date
    where e.assigned_at >= ((
        i.operational_date::timestamp - d.local_utc_offset_minutes * interval '1 minute'
    ) at time zone 'UTC')
), spend as (
    select e.instance_id, e.assignment_unit_id, e.guest_key,
           coalesce(sum(t.net_revenue),0)::numeric(18,2) as prior_revenue
    from eligible e left join marts.fct_transaction_line t
      on t.sailing_key=e.sailing_key and t.guest_key=e.guest_key
      and t.service_date_key=e.date_key and t.event_at < e.assigned_at
      and t.posting_date_key::date < (e.assigned_at at time zone 'UTC')::date
    group by 1,2,3
)
select instance_id, assignment_unit_id as evaluation_unit_id,
       count(*) as prior_eligible_guests, sum(prior_revenue) as prior_revenue
from spend group by 1,2
"""
OVERLAP = """
with overlap_matches as (
    select distinct e.instance_id, e.guest_key, e.sailing_key
    from marts.fct_campaign_exposure e
    join marts.fct_campaign_exposure other on other.guest_key=e.guest_key
      and other.sailing_key=e.sailing_key and other.instance_id<>e.instance_id
      and other.arm='treatment' and other.window_start_at<e.window_end_at
      and e.window_start_at<other.window_end_at
)
select e.ship_key, e.promotion_key, e.campaign_key, e.arm,
       count(*) eligible_assignments,
       count(o.instance_id) overlapping_treatment_assignments
from marts.fct_campaign_exposure e
left join overlap_matches o using (instance_id, guest_key, sailing_key)
group by 1,2,3,4
"""
# Independent commercial context, not the assignment-specific counterfactual.
COMMERCIAL_CONTEXT = """
with day_context as (
    select *, max(day_number) filter (where day_type='sea')
       over (partition by sailing_key) as last_sea
    from marts.mart_sailing_day_context
), selected as (
    select t.ship_key, t.sailing_key, t.event_id, t.receipt_id,
        t.completed_sale_receipt, t.net_revenue, t.quantity,
        case
          when r.revenue_center='Bars' and t.hour_key in ('16','17') then 'bar_16_18'
          when r.revenue_center='Bars' and t.hour_key in ('18','19') then 'bar_18_20'
          when r.revenue_center='Spa' and d.day_type='port' then 'spa_port_day'
          when r.revenue_center='Spa' and d.day_type='sea' then 'spa_sea_day'
          when r.revenue_center='Retail' and d.day_type='sea'
            and d.day_number=d.last_sea then 'retail_last_sea_day'
          when r.revenue_center='Retail' and d.day_type='debark'
            and t.hour_key between '06' and '11' then 'retail_debark_morning'
        end as window_label
    from marts.fct_transaction_line t
    join day_context d on d.sailing_key=t.sailing_key and d.date_key=t.service_date_key
    join marts.dim_revenue_center r using (revenue_center_key)
)
select ship_key, window_label, count(distinct sailing_key) as sailings_with_events,
       count(distinct (sailing_key, receipt_id)) filter (where completed_sale_receipt)
           as observed_sale_receipts,
       sum(quantity) filter (where completed_sale_receipt) as observed_sale_units,
       sum(net_revenue)::numeric(18,2) as observed_net_revenue
from selected where window_label is not null group by 1,2
"""
SPA_CAPACITY = """
select o.ship_key, count(distinct o.sailing_key) as sailings,
       count(*) as operation_records, sum(o.available_capacity) as available_capacity,
       sum(o.planned_capacity) as planned_capacity,
       sum(o.reservations_requested) as reservations_requested,
       sum(o.reservations_fulfilled) as reservations_fulfilled,
       sum(o.lost_reservations) as lost_reservations
from marts.mart_venue_operations o
join marts.dim_venue v using (venue_key)
join marts.dim_revenue_center r using (revenue_center_key)
join marts.mart_sailing_day_context d on d.sailing_key=o.sailing_key and d.date_key=o.date_key
where r.revenue_center='Spa' and d.day_type='port'
group by o.ship_key
"""
VINTAGE_RISK = """
with actual as (
    select ship_key, date_trunc('month', service_date_key::date)::date AS month,
           sum(net_revenue) as final_revenue
    from marts.fct_transaction_line group by 1,2
), vintage as (
    select ship_key, month, sum(net_revenue) as reconstructed_revenue
    from marts.mart_financial_recognition_vintage group by 1,2
)
select coalesce(a.ship_key,v.ship_key) as ship_key, coalesce(a.month,v.month) as month,
       coalesce(a.final_revenue,0)::numeric(18,2) as final_revenue,
       coalesce(v.reconstructed_revenue,0)::numeric(18,2) as reconstructed_revenue,
       (coalesce(v.reconstructed_revenue,0)-coalesce(a.final_revenue,0))::numeric(18,2)
           as difference
from actual a full join vintage v using (ship_key,month)
"""
MEASUREMENT = "select * from marts.mart_promotion_measurement"


# Notebook 02: read narrow, owned instance partitions through the shared
# read-only interface. Do not retrieve the exposure population for the funnel.
FUNNEL_COUNTS = """
select e.ship_key, e.promotion_key, e.campaign_key, l.campaign_channel, e.arm,
       count(*) as eligible_assigned,
       count(distinct (e.instance_id, e.guest_key, e.sailing_key)) as distinct_opportunities,
       count(distinct e.guest_key) as unique_guests,
       count(distinct (e.instance_id, e.assignment_unit_id)) as assignment_units,
       count(distinct e.sailing_key) as independent_sailings,
       count(distinct e.guest_key) filter (where e.exposed) as unique_reached_guests,
       count(*) filter (where e.exposed) as exposed,
       count(*) filter (where e.engaged) as engaged,
       count(*) filter (where e.redeemed) as redeemed,
       count(*) filter (where e.converted) as converted,
       count(*) filter (where e.exposed and e.converted) as converted_reached
from marts.fct_campaign_exposure e
join marts.mart_promotion_labels l using (promotion_key, campaign_key)
group by 1,2,3,4,5
order by 1,2,3,4,5
"""

OBSERVATIONS_SCOPE = """
with guest_units as (
    select instance_id, assignment_unit_id, min(guest_key) as guest_key
    from marts.fct_campaign_exposure
    where assignment_unit='guest' and instance_id=any(%s)
    group by 1,2 having count(distinct guest_key)=1
)
select o.instance_id, o.component_id, o.component_type, o.evaluation_unit_id,
       o.arm, o.assignment_method, o.assignment_unit, o.eligible_guests,
       o.promotion_key, o.campaign_key, o.sailing_key, o.ship_key, o.itinerary_id,
       o.season_group, o.day_type, o.weekday, o.local_start_hour,
       o.window_attribution_complete, o.observed_net_revenue, o.observed_margin,
       g.guest_key
from marts.mart_promotion_assignment_observations o
left join guest_units g on g.instance_id=o.instance_id
    and g.assignment_unit_id=o.evaluation_unit_id
where o.instance_id=any(%s)
"""

# Point totals use the already certified cents, so additive measures can be
# preaggregated without changing unit-level rounding or cost allocation.
COMPONENTS_SCOPE = """
select instance_id, component_type, count(*) as treatment_unit_count,
       sum(observed_net_revenue) as observed_net_revenue,
       sum(counterfactual_net_revenue) as counterfactual_net_revenue,
       sum(observed_margin) as observed_margin,
       sum(counterfactual_margin) as counterfactual_margin,
       sum(execution_cost) as execution_cost
from marts.fct_promotion_evaluation
where instance_id=any(%s)
group by 1,2
"""

MEASUREMENT_SCOPE = """
select instance_id, evaluation_unit_id, component_id, component_type,
       eligible_guests, measurement_complete, paid_purchases, paid_receipts,
       paid_units, paid_bookings, net_revenue, discounted_sales, off_rate_sales,
       arm, assignment_method, guest_key, assignment_unit, ship_key, sailing_key,
       promotion_key, campaign_key, effect_code, itinerary_id, season_group,
       day_type, weekday, local_start_hour, declared_discount_rate,
       design_window_valid, capacity_adequate,
       placebo_preassignment_complete, placebo_untreated_complete
from marts.mart_promotion_measurement
where instance_id=any(%s)
"""


# Compact independent itinerary/assignment evidence, one row per E5 instance.
# Only proven absence of an earlier sea day is a structural exclusion.
# All uncertain itinerary or timing evidence remains in the required population.
PREPERIOD_SCOPE = """
with assigned as (
    select instance_id, sailing_key, min(window_start_at) as window_start,
           max(window_start_at) as last_window_start,
           min(assigned_at) as first_assignment,
           count(*) filter (where assigned_at is null) as missing_assignments
    from marts.fct_campaign_exposure
    where instance_id=any(%s)
    group by 1,2
), target as (
    select a.instance_id, a.sailing_key, a.first_assignment, a.missing_assignments,
           s.embark_date_key::date as embark_date,
           min(d.operational_date) as promotion_date,
           count(d.operational_date)=1
             and coalesce(bool_and(d.day_type='port' and d.eligible_cruise_day),false)
             and a.window_start=a.last_window_start as valid_target
    from assigned a
    left join marts.dim_sailing s using (sailing_key)
    left join marts.mart_sailing_day_context d on d.sailing_key=a.sailing_key
       and d.operational_date=(a.window_start at time zone 'UTC'
           + d.local_utc_offset_minutes * interval '1 minute')::date
    group by a.instance_id,a.sailing_key,a.first_assignment,a.missing_assignments,
             s.embark_date_key,a.window_start,a.last_window_start
), prior as (
    select t.instance_id,t.valid_target,t.promotion_date,t.embark_date,
           t.missing_assignments,
           count(distinct d.operational_date) as earlier_days,
           count(distinct d.operational_date) filter (where d.day_type='sea') as earlier_sea_days,
           count(distinct d.operational_date) filter (
               where d.day_type='sea' and d.eligible_cruise_day
                 and d.local_utc_offset_minutes is not null
                 and (((d.operational_date+1)::timestamp
                     - d.local_utc_offset_minutes * interval '1 minute')
                     at time zone 'UTC') <= t.first_assignment
           ) as preassignment_sea_days
    from target t
    left join marts.mart_sailing_day_context d on d.sailing_key=t.sailing_key
       and d.operational_date>=t.embark_date and d.operational_date<t.promotion_date
    group by t.instance_id,t.sailing_key,t.valid_target,t.promotion_date,t.embark_date,
             t.missing_assignments
)
select instance_id,
       case when valid_target and earlier_days=promotion_date-embark_date
                 and earlier_sea_days=0 then 'structurally_unavailable'
            when valid_target and earlier_days=promotion_date-embark_date
                 and missing_assignments=0 and preassignment_sea_days>0
                 then 'eligible_preperiod'
            else 'unverified_preperiod' end as preperiod_status,
       earlier_sea_days, preassignment_sea_days
from prior
"""
