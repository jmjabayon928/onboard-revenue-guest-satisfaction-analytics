{{ config(materialized='view', schema='marts') }}

select {{ analytics_key(['r.sailing_id']) }} as sailing_key,
    {{ analytics_key(['s.ship_id']) }} as ship_key,
    to_char(r.posting_date, 'YYYY-MM-DD') as posting_date_key,
    to_char(r.service_date, 'YYYY-MM-DD') as service_date_key,
    r.difference_reason, count(*) as event_count,
    sum(r.actual_posting_net_cents) / 100 as posting_net_amount,
    sum(r.actual_posting_tax_cents) / 100 as posting_tax_amount,
    sum(r.actual_posting_cogs_cents) / 100 as posting_cost_basis,
    sum(r.actual_posting_variable_cents) / 100 as posting_variable_cost,
    sum(r.actual_service_net_cents) / 100 as service_net_revenue,
    sum(r.actual_service_tax_cents) / 100 as service_tax,
    sum(r.actual_service_cogs_cents) / 100 as service_cogs,
    sum(r.actual_service_variable_cents) / 100 as service_variable_cost,
    sum(r.explained_net_difference_cents) / 100 as explained_net_difference,
    sum(r.explained_tax_difference_cents) / 100 as explained_tax_difference,
    sum(r.explained_cost_difference_cents) / 100 as explained_cost_difference,
    sum(r.explained_variable_difference_cents) / 100 as explained_variable_difference
from {{ ref('int_financial_reconciliation') }} as r
join {{ ref('stg_sailings') }} as s on r.sailing_id = s.sailing_id
group by r.sailing_id, s.ship_id, r.posting_date, r.service_date, r.difference_reason
