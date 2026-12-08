{{ config(materialized='view', schema='marts') }}

select instance_id, promotion_key, campaign_key, ship_key, sailing_key,
    bool_and(complete_scope_supported) as comparison_supported,
    count(distinct evaluation_unit_id) as treatment_units,
    min(control_units) as minimum_control_units,
    min(control_sailings) as minimum_control_sailings
from {{ ref('int_promotion_comparison') }}
group by instance_id, promotion_key, campaign_key, ship_key, sailing_key
