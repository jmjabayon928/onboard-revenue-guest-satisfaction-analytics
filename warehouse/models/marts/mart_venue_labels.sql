{{ config(materialized='view', schema='marts') }}

select {{ analytics_key(['venue_id', 'effective_from']) }} as venue_key,
    {{ analytics_key(['ship_id']) }} as ship_key, name as venue_name
from {{ ref('stg_venues') }}
