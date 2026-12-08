{{ config(materialized='table', schema='marts', indexes=[{'columns': ['instance_id', 'guest_key']}]) }}

select instance_id, guest_key, sailing_key, ship_key, promotion_key, campaign_key,
    assignment_unit_id, arm, eligibility_at, assigned_at, exposed, engaged, redeemed,
    converted, window_start_at, window_end_at, assignment_method, assignment_unit
from {{ ref('int_campaign_activity') }}
