{{ config(materialized='view', schema='marts') }}

select {{ analytics_key(['product_id', 'effective_from']) }} as product_key,
    name as product_name, commercial_model, recognition_rate,
    unit_price as catalog_price, unit_cost as catalog_cost
from {{ ref('stg_products') }}
