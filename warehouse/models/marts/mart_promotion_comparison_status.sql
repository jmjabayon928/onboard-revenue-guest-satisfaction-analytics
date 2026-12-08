{{ config(materialized='view', schema='marts') }}

with comparisons as (
    select instance_id, bool_and(complete_scope_supported) as comparison_supported,
        count(distinct evaluation_unit_id) as treatment_units,
        min(control_units) as minimum_control_units,
        min(control_sailings) as minimum_control_sailings
    from {{ ref('int_promotion_comparison') }}
    group by instance_id
), populations as (
    select instance_id, count(distinct assignment_unit_id) as assigned_units
    from {{ ref('int_promotion_members') }}
    group by instance_id
), costs as (
    select instance_id, sum(cost_amount)::numeric(18,2) as posted_execution_cost
    from {{ ref('stg_campaign_costs') }}
    where posting_date <= {{ cutoff_date() }}
    group by instance_id
)
select i.instance_id, i.promotion_key, i.campaign_key, i.ship_key, i.sailing_key,
    coalesce(c.comparison_supported, false) as comparison_supported,
    coalesce(c.treatment_units, 0) as treatment_units,
    c.minimum_control_units, c.minimum_control_sailings,
    coalesce(k.posted_execution_cost, 0)::numeric(18,2) as posted_execution_cost,
    case when p.assigned_units is null then 'no_eligible_units'
        when c.instance_id is null then 'control_only'
        when c.comparison_supported then 'supported'
        else 'unsupported' end as comparison_status
from {{ ref('int_promotion_instances') }} as i
left join comparisons as c on i.instance_id = c.instance_id
left join populations as p on i.instance_id = p.instance_id
left join costs as k on i.instance_id = k.instance_id
