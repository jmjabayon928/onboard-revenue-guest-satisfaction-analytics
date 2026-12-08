{{ config(materialized='view', schema='marts') }}

select {{ analytics_key(['p.promotion_id']) }} as promotion_key,
    {{ analytics_key(['p.campaign_id']) }} as campaign_key,
    p.offer_name, p.discount_rate, c.objective, c.channel as campaign_channel
from {{ ref('stg_promotions') }} as p
join {{ ref('stg_campaigns') }} as c on p.campaign_id = c.campaign_id
