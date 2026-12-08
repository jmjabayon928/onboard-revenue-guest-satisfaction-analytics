{{ config(
    pre_hook="{{ prepare_stage('transactions') }}",
    post_hook="{{ audit_stage('transactions') }}",
    indexes=[{'columns': ['event_id']}, {'columns': ['sale_line_id']}, {'columns': ['sailing_id', 'guest_id']}]
) }}
-- depends_on: {{ source('raw', 'transactions') }}
-- depends_on: {{ ref('stg_guest_sailings') }}
-- depends_on: {{ ref('stg_sailings') }}
-- depends_on: {{ ref('stg_itinerary_days') }}
-- depends_on: {{ ref('stg_products') }}
-- depends_on: {{ ref('stg_venues') }}

select
    event_id,
    receipt_id,
    sale_line_id,
    original_sale_line_id,
    guest_id,
    sailing_id,
    product_id,
    venue_id,
    purchase_at,
    event_at,
    service_date,
    posting_date,
    quantity,
    unit_price,
    discount_amount,
    tax_amount,
    unit_cost,
    other_variable_cost,
    booking_value,
    currency,
    channel,
    status,
    event_type,
    service_status,
    money_unit,
    reason_code,
    source_system,
    batch_id,
    source_row_number,
    schema_version,
    refund_amount,
    net_adjustment,
    cogs_delta,
    service_status_at,
    adjustment_authority_ref
from pg_temp.aurelia_stage_work
where reject_rule is null
