{{ config(materialized='table', schema='marts') }}

select {{ analytics_key(["itinerary_id"]) }} as itinerary_key, itinerary_id, region, nights
from {{ ref('stg_itineraries') }}
