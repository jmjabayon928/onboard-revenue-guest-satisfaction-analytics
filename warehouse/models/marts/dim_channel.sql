{{ config(materialized='table', schema='marts') }}

with channels as (
    select channel from {{ ref('stg_transactions') }}
    union select booking_channel from {{ ref('stg_guest_sailings') }}
    union select channel from {{ ref('stg_campaigns') }}
    union select channel from {{ ref('stg_campaign_exposures') }}
)
select {{ analytics_key(["channel"]) }} as channel_key, channel from channels where channel is not null
