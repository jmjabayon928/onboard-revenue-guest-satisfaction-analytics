with expected as (
    select o.instance_id, o.evaluation_unit_id, o.component_id, o.eligible_guests,
        o.observed_net_revenue
    from {{ ref('mart_promotion_assignment_observations') }} o
    join {{ ref('int_promotion_instances') }} i using (instance_id)
    join {{ ref('stg_venues') }} v on v.venue_id=i.venue_id and v.ship_id=i.ship_id
        and i.operational_date>=v.effective_from
        and (v.effective_to_exclusive is null or i.operational_date<v.effective_to_exclusive)
    where i.promotion_id='happy_hour' or v.revenue_center='Spa'
), actual as (
    select * from {{ ref('mart_promotion_measurement') }}
)
select e.instance_id, e.evaluation_unit_id, e.component_id
from expected e left join actual a using (instance_id, evaluation_unit_id, component_id)
where a.instance_id is null or a.eligible_guests<>e.eligible_guests
    or (a.measurement_complete and a.net_revenue<>e.observed_net_revenue)
union all
select e.instance_id, e.evaluation_unit_id, 'placebo'
from expected e
left join actual a on a.instance_id=e.instance_id and a.evaluation_unit_id=e.evaluation_unit_id
    and a.component_type='placebo'
where e.component_id='window' and (a.instance_id is null or a.eligible_guests<>e.eligible_guests)
union all
select instance_id, evaluation_unit_id, component_id from actual
where covered_guests>eligible_guests
    or (not measurement_complete and (net_revenue is not null or paid_receipts is not null
        or paid_bookings is not null))
    or (measurement_complete and (covered_guests<>eligible_guests or paid_purchases<paid_receipts))
    or (component_type='placebo' and measurement_complete and (
        placebo_preassignment_complete is distinct from true
        or placebo_untreated_complete is distinct from true))
union all
select instance_id, evaluation_unit_id, component_id from actual
group by 1,2,3 having count(*)<>1
