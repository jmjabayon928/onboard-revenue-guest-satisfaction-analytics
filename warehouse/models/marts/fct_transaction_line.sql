{{ config(materialized='table', schema='marts', indexes=[{'columns': ['event_id']}, {'columns': ['guest_key', 'sailing_key']}, {'columns': ['service_date_key']}]) }}

select
    f.event_id, f.receipt_id, f.original_sale_line_id, g.guest_key, g.sailing_key,
    {{ analytics_key(["p.product_id", "p.effective_from"]) }} as product_key,
    {{ analytics_key(["v.venue_id", "v.effective_from"]) }} as venue_key,
    {{ analytics_key(["p.revenue_center"]) }} as revenue_center_key,
    to_char({{ utc_date('f.purchase_at') }}, 'YYYY-MM-DD') as purchase_date_key,
    to_char(f.service_date, 'YYYY-MM-DD') as service_date_key,
    to_char(f.posting_date, 'YYYY-MM-DD') as posting_date_key,
    f.event_at,
    lpad(extract(hour from (f.service_at at time zone 'UTC'
        + d.local_utc_offset_minutes * interval '1 minute'))::integer::text, 2, '0') as hour_key,
    tv.guest_version_key as transaction_guest_version_key,
    g.embark_guest_version_key,
    {{ analytics_key(["f.channel"]) }} as channel_key,
    f.event_type, f.gross_sales, f.discount_amount, f.refund_amount, f.net_adjustment,
    f.net_revenue, f.tax_collected, f.recognized_cogs, f.other_variable_cost,
    f.event_type = 'sale' as completed_sale_receipt,
    g.ship_key, f.sale_line_id, f.purchase_at, f.quantity, f.unit_price, f.booking_value,
    p.commercial_model, 'delivered'::text as service_status,
    g.cabin_category_key, g.party_type_key, g.channel_key as booking_channel_key,
    f.event_type = 'sale' and f.gross_sales > f.discount_amount as positive_completed_purchase,
    g.embark_loyalty_tier_key, f.adjustment_authority_ref, f.reason_code
from {{ ref('int_recognized_financial') }} as f
left join {{ ref('int_guest_sailing') }} as g
    on f.guest_id = g.guest_id and f.sailing_id = g.sailing_id
left join {{ ref('stg_itinerary_days') }} as d
    on f.sailing_id = d.sailing_id and f.service_date = d.operational_date
left join {{ ref('stg_products') }} as p
    on f.product_id = p.product_id and f.service_date >= p.effective_from
    and (f.service_date < p.effective_to_exclusive or p.effective_to_exclusive is null)
left join {{ ref('stg_venues') }} as v
    on f.venue_id = v.venue_id and f.service_date >= v.effective_from
    and (f.service_date < v.effective_to_exclusive or v.effective_to_exclusive is null)
left join {{ ref('dim_guest_version') }} as tv
    on g.guest_key = tv.guest_key and f.event_at >= tv.effective_from
    and (f.event_at < tv.effective_to or tv.effective_to is null)
