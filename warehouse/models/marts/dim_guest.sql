{{ config(materialized='table', schema='marts') }}

select {{ analytics_key(["guest_id"]) }} as guest_key, guest_id, age_band, country_code
from {{ ref('stg_guests') }}
