{{ config(materialized='table', schema='marts') }}

select {{ analytics_key(["ship_id"]) }} as ship_key, ship_id, lower_berths, max_capacity
from {{ ref('stg_ships') }}
