{{ config(materialized='table', schema='marts') }}

select
    {{ analytics_key(["promotion_id"]) }} as promotion_key,
    promotion_id,
    {{ analytics_key(["campaign_id"]) }} as campaign_key
from {{ ref('stg_promotions') }}
