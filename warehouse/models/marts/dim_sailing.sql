{{ config(materialized='table', schema='marts') }}

select
    {{ analytics_key(["sailing_id"]) }} as sailing_key,
    sailing_id,
    {{ analytics_key(["ship_id"]) }} as ship_key,
    {{ analytics_key(["itinerary_id"]) }} as itinerary_key,
    to_char(embark_date, 'YYYY-MM-DD') as embark_date_key,
    to_char(debark_date, 'YYYY-MM-DD') as debark_date_key,
    embark_at,
    debark_at
from {{ ref('stg_sailings') }}
