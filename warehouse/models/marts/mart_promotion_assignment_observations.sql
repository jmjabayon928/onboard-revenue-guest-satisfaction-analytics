{{ config(materialized='view', schema='marts') }}

select instance_id, component_id, component_type, evaluation_unit_id, arm, assignment_method,
    assignment_unit, eligible_guests, promotion_key, campaign_key, sailing_key, ship_key,
    itinerary_id, season_group, day_type, weekday, local_start_hour, operational_date,
    start_at, end_at, window_attribution_complete, observed_net_revenue, observed_margin
from {{ ref('int_promotion_observed') }}
