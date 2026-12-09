{{ config(materialized='table', schema='marts') }}

select
    {{ analytics_key(["product_id", "effective_from"]) }} as product_key,
    product_id,
    
    {{ analytics_key(["revenue_center"]) }} as revenue_center_key,
    effective_from,
    effective_to_exclusive as effective_to
from {{ ref('stg_products') }}
