{{ config(materialized='view', schema='marts') }}

select
    date_key, sailing_key, ship_key, embark_loyalty_tier_key,
    cabin_category_key, party_type_key, channel_key, count(*)::integer as pcd
from {{ ref('fct_guest_cruise_day') }}
where eligible_pcd
group by date_key, sailing_key, ship_key, embark_loyalty_tier_key,
    cabin_category_key, party_type_key, channel_key
