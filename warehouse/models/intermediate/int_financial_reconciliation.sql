{{ config(materialized='table', schema='intermediate', indexes=[{'columns': ['event_id']}]) }}

-- Independent control starts from typed, normalized staging events, not the
-- posting or recognition projection. Amounts are compared by event identity.
with raw_events as (
    select *
    from {{ ref('stg_transactions') }}
    where status = 'completed' and {{ utc_date('event_at') }} <= {{ cutoff_date() }}
        and posting_date <= {{ cutoff_date() }}
), originals as (
    select *
    from raw_events where event_type = 'sale'
), expected as (
    select e.event_id, e.event_type, e.sale_line_id, e.original_sale_line_id,
        coalesce(s.service_date, e.service_date) as service_date,
        e.posting_date, e.sailing_id, e.guest_id, e.product_id, e.venue_id,
        case
            when e.event_type = 'sale' then round(e.quantity * e.unit_price * 100, 0)
            when e.event_type = 'void' then -round(s.quantity * s.unit_price * 100, 0)
            else 0
        end as gross_cents,
        case when e.event_type = 'sale' then e.discount_amount * 100
            when e.event_type = 'void' then -s.discount_amount * 100 else 0 end as discount_cents,
        e.refund_amount * 100 as refund_cents,
        e.net_adjustment * 100 as adjustment_cents,
        (case when e.event_type = 'void' then -s.tax_amount else e.tax_amount end) * 100 as tax_cents,
        case when e.event_type = 'sale' then round(e.quantity * e.unit_cost * 100, 0)
            when e.event_type = 'void' then -round(s.quantity * s.unit_cost * 100, 0)
            else e.cogs_delta * 100 end as cogs_cents,
        (case when e.event_type = 'void' then -s.other_variable_cost
            else e.other_variable_cost end) * 100 as variable_cents,
        case
            when e.event_type = 'void' or exists (
                select 1 from raw_events as v where v.event_type = 'void'
                    and v.original_sale_line_id = coalesce(e.original_sale_line_id, e.sale_line_id)
            ) then 'voided'
            when coalesce(s.service_date, e.service_date) > {{ cutoff_date() }} then 'future_service'
            when s.event_id is not null and {{ utc_date('s.service_status_at') }} > {{ cutoff_date() }}
                then 'outcome_not_known'
            when coalesce(s.service_status, e.service_status) = 'delivered' then 'delivered'
            when coalesce(s.service_status, e.service_status) in ('cancelled', 'unfulfilled')
                then 'never_delivered'
            else 'prepaid'
        end as difference_reason
    from raw_events as e
    left join originals as s
        on coalesce(e.original_sale_line_id, e.sale_line_id) = s.sale_line_id
), posting as (
    select
        event_id, event_type, sale_line_id, original_sale_line_id, service_date,
        posting_date, sailing_id, guest_id, product_id, venue_id,
        gross_sales * 100 as gross_cents, discount_amount * 100 as discount_cents,
        refund_amount * 100 as refund_cents, net_adjustment * 100 as adjustment_cents,
        tax_collected * 100 as tax_cents, cost_basis * 100 as cogs_cents,
        other_variable_cost * 100 as variable_cents
    from {{ ref('int_financial_posting') }}
), recognized as (
    select f.event_id, f.event_type, f.sale_line_id, f.original_sale_line_id,
        f.service_date_key, f.posting_date_key, f.sailing_key, f.guest_key,
        f.product_key, f.venue_key,
        f.gross_sales * 100 as gross_cents, f.discount_amount * 100 as discount_cents,
        f.refund_amount * 100 as refund_cents, f.net_adjustment * 100 as adjustment_cents,
        f.tax_collected * 100 as tax_cents, f.recognized_cogs * 100 as cogs_cents,
        f.other_variable_cost * 100 as variable_cents, f.net_revenue * 100 as net_cents
    from {{ ref('fct_transaction_line') }} as f
), ids as (
    select event_id from expected
    union select event_id from posting
    union select event_id from recognized
), compared as (
    select ids.event_id, e.event_type, e.sale_line_id, e.original_sale_line_id,
        e.service_date, e.posting_date, e.sailing_id, e.guest_id, e.product_id, e.venue_id,
        e.difference_reason,
        e.event_id is not null as expected_posting,
        e.difference_reason = 'delivered' as expected_recognized,
        p.event_id is not null as actual_posting,
        f.event_id is not null as actual_recognized,
        e.gross_cents - e.discount_cents - e.refund_cents + e.adjustment_cents as expected_posting_net_cents,
        p.gross_cents - p.discount_cents - p.refund_cents + p.adjustment_cents as actual_posting_net_cents,
        e.tax_cents as expected_posting_tax_cents, p.tax_cents as actual_posting_tax_cents,
        e.cogs_cents as expected_posting_cogs_cents, p.cogs_cents as actual_posting_cogs_cents,
        e.variable_cents as expected_posting_variable_cents, p.variable_cents as actual_posting_variable_cents,
        case when e.difference_reason = 'delivered' then
            e.gross_cents - e.discount_cents - e.refund_cents + e.adjustment_cents else 0 end
            as expected_service_net_cents,
        coalesce(f.net_cents, 0) as actual_service_net_cents,
        case when e.difference_reason = 'delivered' then e.tax_cents else 0 end
            as expected_service_tax_cents,
        coalesce(f.tax_cents, 0) as actual_service_tax_cents,
        case when e.difference_reason = 'delivered' then e.cogs_cents else 0 end
            as expected_service_cogs_cents,
        coalesce(f.cogs_cents, 0) as actual_service_cogs_cents,
        case when e.difference_reason = 'delivered' then e.variable_cents else 0 end
            as expected_service_variable_cents,
        coalesce(f.variable_cents, 0) as actual_service_variable_cents,
        (
            p.event_id is not null and e.event_id is not null
            and row(p.event_type, p.sale_line_id, p.original_sale_line_id, p.service_date,
                p.posting_date, p.sailing_id, p.guest_id, p.product_id, p.venue_id)
                is not distinct from row(e.event_type, e.sale_line_id, e.original_sale_line_id,
                    e.service_date, e.posting_date, e.sailing_id, e.guest_id, e.product_id, e.venue_id)
            and row(p.gross_cents, p.discount_cents, p.refund_cents, p.adjustment_cents,
                p.tax_cents, p.cogs_cents, p.variable_cents)
                is not distinct from row(e.gross_cents, e.discount_cents, e.refund_cents,
                    e.adjustment_cents, e.tax_cents, e.cogs_cents, e.variable_cents)
        ) as posting_matches,
        case when e.difference_reason = 'delivered' then (
            f.event_id is not null
            and row(f.event_type, f.sale_line_id, f.original_sale_line_id,
                f.service_date_key, f.posting_date_key, f.sailing_key, f.guest_key,
                f.product_key, f.venue_key)
                is not distinct from row(e.event_type, e.sale_line_id, e.original_sale_line_id,
                    to_char(e.service_date, 'YYYY-MM-DD'), to_char(e.posting_date, 'YYYY-MM-DD'),
                    {{ analytics_key(['e.sailing_id']) }}, {{ analytics_key(['e.guest_id']) }},
                    dp.product_key, dv.venue_key)
            and row(f.gross_cents, f.discount_cents, f.refund_cents, f.adjustment_cents,
                f.tax_cents, f.cogs_cents, f.variable_cents, f.net_cents)
                is not distinct from row(e.gross_cents, e.discount_cents, e.refund_cents,
                    e.adjustment_cents, e.tax_cents, e.cogs_cents, e.variable_cents,
                    e.gross_cents - e.discount_cents - e.refund_cents + e.adjustment_cents)
        ) else f.event_id is null end as recognition_matches
    from ids
    left join expected as e using (event_id)
    left join posting as p using (event_id)
    left join recognized as f using (event_id)
    left join {{ ref('dim_product') }} as dp on e.product_id = dp.product_id
        and e.service_date >= dp.effective_from
        and (e.service_date < dp.effective_to or dp.effective_to is null)
    left join {{ ref('dim_venue') }} as dv on e.venue_id = dv.venue_id
        and e.service_date >= dv.effective_from
        and (e.service_date < dv.effective_to or dv.effective_to is null)
)
select *,
    expected_service_net_cents - expected_service_cogs_cents - expected_service_variable_cents
        as expected_service_margin_cents,
    actual_service_net_cents - actual_service_cogs_cents - actual_service_variable_cents
        as actual_service_margin_cents,
    expected_posting_net_cents - expected_service_net_cents as explained_net_difference_cents,
    expected_posting_tax_cents - expected_service_tax_cents as explained_tax_difference_cents,
    expected_posting_cogs_cents - expected_service_cogs_cents as explained_cost_difference_cents,
    expected_posting_variable_cents - expected_service_variable_cents as explained_variable_difference_cents
from compared
