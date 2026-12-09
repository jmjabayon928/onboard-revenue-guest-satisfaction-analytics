{{ config(materialized='table', schema='marts') }}

select
    {{ analytics_key(["venue_id", "effective_from"]) }} as venue_key,
    venue_id,
    {{ analytics_key(["ship_id"]) }} as ship_key,
    {{ analytics_key(["revenue_center"]) }} as revenue_center_key,
    effective_from,
    effective_to_exclusive as effective_to
from {{ ref('stg_venues') }}
