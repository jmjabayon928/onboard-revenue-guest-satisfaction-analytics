{{ config(materialized='table', schema='marts') }}

select
    {{ analytics_key(["sailing_id", "operational_date"]) }} as itinerary_day_key,
    {{ analytics_key(["sailing_id"]) }} as sailing_key,
    to_char(operational_date, 'YYYY-MM-DD') as date_key,
    day_type,
    day_number
from {{ ref('stg_itinerary_days') }}
