{{ config(materialized='table', schema='intermediate', indexes=[{'columns': ['event_id']}]) }}

-- depends_on: {{ ref('int_financial_violations') }}
select
    e.event_id, e.event_type, e.sale_line_id, e.original_sale_line_id,
    e.guest_id, e.sailing_id, e.product_id, e.venue_id,
    coalesce(s.receipt_id, e.receipt_id) as receipt_id,
    coalesce(s.purchase_at, e.purchase_at) as purchase_at,
    coalesce(s.service_date, e.service_date) as service_date,
    e.posting_date, e.event_at,
    e.quantity, e.unit_price, e.booking_value, e.channel,
    e.reason_code, e.adjustment_authority_ref,
    e.source_system, e.batch_id, e.source_row_number, e.schema_version,
    coalesce(s.service_status_at, e.service_status_at) as service_outcome_at,
    case
        when s.service_status_at is not null and (
            s.service_status_at at time zone 'UTC'
            + d.local_utc_offset_minutes * interval '1 minute')::date = s.service_date
            then s.service_status_at
        when e.original_sale_line_id is null and e.event_type = 'adjustment'
            and e.reason_code = 'net_gaming_settlement' and (
                e.event_at at time zone 'UTC'
                + d.local_utc_offset_minutes * interval '1 minute')::date = e.service_date
            then e.event_at
    end as service_at,
    coalesce(s.recognition_state,
        case when e.event_type = 'adjustment' and e.service_status = 'delivered'
            and e.service_date <= {{ cutoff_date() }} then 'delivered' else 'prepaid' end)
        as recognition_state,
    case when e.event_type = 'sale' then e.sale_gross
        when e.event_type = 'void' then -s.sale_gross else 0 end as gross_sales,
    case when e.event_type = 'sale' then e.discount_amount
        when e.event_type = 'void' then -s.discount_amount else 0 end as discount_amount,
    e.refund_amount, e.net_adjustment,
    case when e.event_type = 'void' then -s.tax_amount else e.tax_amount end as tax_collected,
    case when e.event_type = 'sale' then e.sale_cogs
        when e.event_type = 'void' then -s.sale_cogs else e.cogs_delta end as cost_basis,
    case when e.event_type = 'void' then -s.other_variable_cost
        else e.other_variable_cost end as other_variable_cost
from {{ ref('int_financial_events') }} as e
left join {{ ref('int_financial_lifecycle') }} as s
    on coalesce(e.original_sale_line_id, e.sale_line_id) = s.sale_line_id
left join {{ ref('stg_itinerary_days') }} as d
    on e.sailing_id = d.sailing_id
    and coalesce(s.service_date, e.service_date) = d.operational_date
where e.status = 'completed'
