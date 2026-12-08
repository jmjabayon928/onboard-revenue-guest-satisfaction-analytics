with expected as (
    select instance_id, component_id, evaluation_unit_id, observed_net_revenue,
        observed_margin, counterfactual_net_revenue, counterfactual_margin
    from {{ ref('int_promotion_comparison') }} where complete_scope_supported
), actual as (
    select instance_id, component_id, evaluation_unit_id, observed_net_revenue,
        observed_margin, counterfactual_net_revenue, counterfactual_margin
    from {{ ref('fct_promotion_evaluation') }}
), differences as (
    (select * from expected except all select * from actual)
    union all
    (select * from actual except all select * from expected)
), source_costs as (
    select instance_id, sum(cost_amount) as cost
    from {{ ref('stg_campaign_costs') }} where posting_date <= {{ cutoff_date() }}
    group by instance_id
), published_costs as (
    select instance_id, sum(execution_cost) as cost
    from {{ ref('fct_promotion_evaluation') }} group by instance_id
)
select instance_id, 'component_difference' as violation from differences
union all
select p.instance_id, 'execution_cost_difference'
from published_costs as p left join source_costs as s using (instance_id)
where p.cost is distinct from coalesce(s.cost, 0)
union all
select instance_id, 'nonwindow_cost'
from {{ ref('fct_promotion_evaluation') }}
where component_type <> 'window' and execution_cost <> 0
