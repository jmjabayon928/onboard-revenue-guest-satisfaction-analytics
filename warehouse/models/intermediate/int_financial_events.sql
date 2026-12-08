{{ config(materialized='table', schema='intermediate') }}

select *,
    case when event_type = 'sale' then round(quantity * unit_price, 2) else 0 end
        as sale_gross,
    case when event_type = 'sale' then round(quantity * unit_cost, 2) else 0 end
        as sale_cogs
from {{ ref('stg_transactions') }}
where {{ utc_date('event_at') }} <= {{ cutoff_date() }}
    and posting_date <= {{ cutoff_date() }}
