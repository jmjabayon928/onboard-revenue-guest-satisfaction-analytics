{{ config(materialized='view', schema='marts') }}

select {{ analytics_key(['p.product_id', 'p.effective_from']) }} as product_key,
    case when v.ship_id is not null then {{ analytics_key(['v.ship_id']) }} end as ship_key,
    p.name as product_name, p.commercial_model, p.recognition_rate,
    p.unit_price as catalog_price, p.unit_cost as catalog_cost
from {{ ref('stg_products') }} as p
left join {{ ref('stg_venues') }} as v on p.venue_id = v.venue_id
    and p.effective_from >= v.effective_from
    and (p.effective_from < v.effective_to_exclusive or v.effective_to_exclusive is null)
