{{ config(materialized='table', schema='intermediate', indexes=[{'columns': ['instance_id', 'component_id', 'evaluation_unit_id']}]) }}

with controls as (
    select
        promotion_id, ship_id, itinerary_id, season_group, day_type, local_start_hour, weekday,
        component_id, assignment_unit,
        case when assignment_unit = 'guest' then instance_id else '' end as instance_scope,
        count(distinct sailing_id) as control_sailings,
        count(*) as control_units,
        sum(eligible_guests) as control_guests,
        sum(observed_net_revenue) as control_revenue,
        sum(observed_margin) as control_margin
    from {{ ref('int_promotion_observed') }}
    where arm = 'control' and assignment_method = 'randomized'
        and window_attribution_complete
    group by promotion_id, ship_id, itinerary_id, season_group, day_type, local_start_hour, weekday,
        component_id, assignment_unit,
        case when assignment_unit = 'guest' then instance_id else '' end
), matched as (
    select t.*, c.control_sailings, c.control_units, c.control_guests,
        c.control_revenue, c.control_margin,
        coalesce(t.assignment_method = 'randomized' and t.window_attribution_complete and (
            (t.assignment_unit = 'guest' and c.control_units >= 2)
            or (t.assignment_unit in ('sailing', 'venue_time') and c.control_sailings >= 2)
        ) and c.control_guests > 0, false) as comparison_supported
    from {{ ref('int_promotion_observed') }} as t
    left join controls as c on t.promotion_id = c.promotion_id and t.ship_id = c.ship_id
        and t.itinerary_id = c.itinerary_id and t.season_group = c.season_group
        and t.day_type = c.day_type and t.local_start_hour = c.local_start_hour
        and t.weekday = c.weekday
        and t.component_id = c.component_id and t.assignment_unit = c.assignment_unit
        and c.instance_scope = case when t.assignment_unit = 'guest' then t.instance_id else '' end
    where t.arm = 'treatment'
)
select *,
    bool_and(comparison_supported) over (partition by instance_id) as complete_scope_supported,
    case when comparison_supported then
        round(control_revenue / nullif(control_units, 0), 2)
    end::numeric(18,2) as counterfactual_net_revenue,
    case when comparison_supported then
        round(control_margin / nullif(control_units, 0), 2)
    end::numeric(18,2) as counterfactual_margin
from matched
