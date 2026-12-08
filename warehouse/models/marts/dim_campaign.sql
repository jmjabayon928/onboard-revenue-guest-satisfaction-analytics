{{ config(materialized='table', schema='marts') }}

select {{ analytics_key(["campaign_id"]) }} as campaign_key, campaign_id
from {{ ref('stg_campaigns') }}
