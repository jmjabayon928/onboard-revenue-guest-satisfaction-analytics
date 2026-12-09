{{ config(materialized='table', schema='intermediate', indexes=[{'columns': ['sale_line_id']}, {'columns': ['original_sale_line_id']}, {'columns': ['event_id']}]) }}

select *,
    (case when event_type = 'sale' then round(quantity * unit_price, 2) else 0 end)::numeric(18,2)
        as sale_gross,
    (case when event_type = 'sale' then round(quantity * unit_cost, 2) else 0 end)::numeric(18,2)
        as sale_cogs
from {{ ref('stg_transactions') }}
where {{ utc_date('event_at') }} <= {{ cutoff_date() }}
    and posting_date <= {{ cutoff_date() }}
