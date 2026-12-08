{{ config(materialized='table', schema='marts') }}

select {{ analytics_key(["loyalty_tier"]) }} as loyalty_tier_key, loyalty_tier
from (values ('none'), ('bronze'), ('silver'), ('gold'), ('platinum')) as t(loyalty_tier)
