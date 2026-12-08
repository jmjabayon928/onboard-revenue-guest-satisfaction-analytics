{{ config(materialized='table', schema='intermediate', indexes=[{'columns': ['sailing_id', 'guest_id', 'venue_id', 'service_at']}, {'columns': ['sale_line_id']}, {'columns': ['event_id']}]) }}

select
    p.event_id, p.event_type, p.receipt_id, p.sale_line_id, p.original_sale_line_id,
    p.guest_id, p.sailing_id, p.product_id, p.venue_id,
    p.purchase_at, p.service_at, p.service_outcome_at, p.service_date, p.posting_date, p.event_at,
    p.quantity, p.unit_price, p.booking_value, p.channel, p.reason_code, p.adjustment_authority_ref,
    p.gross_sales::numeric(18,2) as gross_sales,
    p.discount_amount::numeric(18,2) as discount_amount,
    p.refund_amount::numeric(18,2) as refund_amount,
    p.net_adjustment::numeric(18,2) as net_adjustment,
    (p.gross_sales - p.discount_amount - p.refund_amount + p.net_adjustment)::numeric(18,2)
        as net_revenue,
    p.tax_collected::numeric(18,2) as tax_collected,
    p.cost_basis::numeric(18,2) as recognized_cogs,
    p.other_variable_cost::numeric(18,2) as other_variable_cost
from {{ ref('int_financial_posting') }} as p
where p.recognition_state = 'delivered' and p.event_type in ('sale', 'refund', 'adjustment')
