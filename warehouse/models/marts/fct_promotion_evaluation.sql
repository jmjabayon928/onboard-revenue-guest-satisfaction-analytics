{{ config(materialized='table', schema='marts') }}

with costs as (
    select instance_id, sum(cost_amount) * 100 as cost_cents
    from {{ ref('stg_campaign_costs') }}
    where posting_date <= {{ cutoff_date() }}
    group by instance_id
), ranked as (
    select c.*,
        count(*) filter (where component_type = 'window') over (partition by c.instance_id)
            as window_units,
        row_number() over (
            partition by c.instance_id, c.component_type order by c.evaluation_unit_id, c.component_id
        ) as unit_rank,
        coalesce(k.cost_cents, 0) as cost_cents
    from {{ ref('int_promotion_comparison') }} as c
    left join costs as k on c.instance_id = k.instance_id
    where c.complete_scope_supported
)
select instance_id, component_id, evaluation_unit_id, sailing_key, ship_key,
    promotion_key, campaign_key, component_type, start_at, end_at,
    observed_net_revenue, counterfactual_net_revenue, observed_margin, counterfactual_margin,
    (case when component_type = 'window' then
        (div(cost_cents, window_units) + case when unit_rank <= mod(cost_cents, window_units)
            then 1 else 0 end) / 100 else 0 end)::numeric(18,2) as execution_cost
from ranked
