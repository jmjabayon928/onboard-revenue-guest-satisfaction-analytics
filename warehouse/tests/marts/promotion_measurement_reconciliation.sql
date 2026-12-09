with expected as (
    select o.instance_id, o.evaluation_unit_id, o.component_id, o.eligible_guests,
        o.observed_net_revenue
    from {{ ref('mart_promotion_assignment_observations') }} o
    join {{ ref('dim_promotion') }} p using (promotion_key)
    where p.promotion_id in ('happy_hour','spa_port_day')
), actual as (
    select * from {{ ref('mart_promotion_measurement') }}
)
select e.instance_id, e.evaluation_unit_id, e.component_id
from expected e left join actual a using (instance_id, evaluation_unit_id, component_id)
where a.instance_id is null or a.eligible_guests<>e.eligible_guests
    or (a.measurement_complete and a.net_revenue<>e.observed_net_revenue)
union all
select instance_id, evaluation_unit_id, component_id from actual
where covered_guests>eligible_guests
    or (not measurement_complete and (net_revenue is not null or paid_receipts is not null
        or paid_bookings is not null))
    or (measurement_complete and (covered_guests<>eligible_guests or paid_purchases<paid_receipts))
union all
select instance_id, evaluation_unit_id, component_id from actual
group by 1,2,3 having count(*)<>1
