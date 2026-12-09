with duplicate_grain as (
    select instance_id, component_id, evaluation_unit_id
    from {{ ref('fct_promotion_evaluation') }}
    group by instance_id, component_id, evaluation_unit_id
    having count(*) > 1
), invalid_keys as (
    select m.instance_id, m.component_id, m.evaluation_unit_id
    from {{ ref('fct_promotion_evaluation') }} as m
    left join {{ ref('dim_sailing') }} as d0 on m.sailing_key = d0.sailing_key
    left join {{ ref('dim_ship') }} as d1 on m.ship_key = d1.ship_key
    left join {{ ref('dim_promotion') }} as d2 on m.promotion_key = d2.promotion_key
    left join {{ ref('dim_campaign') }} as d3 on m.campaign_key = d3.campaign_key
    where m.instance_id is null
        or m.component_id is null
        or m.evaluation_unit_id is null
        or m.sailing_key is null
        or m.ship_key is null
        or m.promotion_key is null
        or m.campaign_key is null
        or m.component_type is null
        or m.start_at is null
        or m.end_at is null
        or m.observed_net_revenue is null
        or m.counterfactual_net_revenue is null
        or m.observed_margin is null
        or m.counterfactual_margin is null
        or m.execution_cost is null
        or (m.sailing_key is not null and d0.sailing_key is null)
        or (m.ship_key is not null and d1.ship_key is null)
        or (m.promotion_key is not null and d2.promotion_key is null)
        or (m.campaign_key is not null and d3.campaign_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
