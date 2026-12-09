{{ config(materialized='table', schema='intermediate') }}

with units as (
    select instance_id, assignment_unit_id, arm, assignment_method,
        count(*) as eligible_guests
    from {{ ref('int_promotion_members') }}
    group by instance_id, assignment_unit_id, arm, assignment_method
), unknown_hours as (
    select distinct c.instance_id
    from {{ ref('int_promotion_components') }} as c
    join {{ ref('int_promotion_instances') }} as i on c.instance_id = i.instance_id
    join {{ ref('int_recognized_financial') }} as f on c.sailing_id = f.sailing_id
        and c.venue_id = f.venue_id and i.operational_date = f.service_date
    where f.service_at is null
), observed as (
    select c.instance_id, c.component_id, m.assignment_unit_id,
        sum(f.net_revenue) as observed_net_revenue,
        sum(f.net_revenue - f.recognized_cogs - f.other_variable_cost) as observed_margin
    from {{ ref('int_promotion_components') }} as c
    join {{ ref('int_promotion_members') }} as m on c.instance_id = m.instance_id
    join {{ ref('int_recognized_financial') }} as f on m.guest_id = f.guest_id
        and m.sailing_id = f.sailing_id and c.venue_id = f.venue_id
        and f.service_at >= c.start_at and f.service_at < c.end_at
    group by c.instance_id, c.component_id, m.assignment_unit_id
)
select c.instance_id, c.component_id, c.component_type,
    u.assignment_unit_id as evaluation_unit_id, u.arm, u.assignment_method,
    i.assignment_unit, u.eligible_guests, i.promotion_id,
    i.sailing_id, i.ship_id, i.itinerary_id, i.season_group,
    i.day_type, i.local_start_hour, i.operational_date, i.weekday,
    i.sailing_key, i.ship_key, i.promotion_key, i.campaign_key, c.start_at, c.end_at,
    h.instance_id is null as window_attribution_complete,
    coalesce(o.observed_net_revenue, 0)::numeric(18,2) as observed_net_revenue,
    coalesce(o.observed_margin, 0)::numeric(18,2) as observed_margin
from {{ ref('int_promotion_components') }} as c
join {{ ref('int_promotion_instances') }} as i on c.instance_id = i.instance_id
join units as u on c.instance_id = u.instance_id
left join observed as o on c.instance_id = o.instance_id and c.component_id = o.component_id
    and u.assignment_unit_id = o.assignment_unit_id
left join unknown_hours as h on c.instance_id = h.instance_id
