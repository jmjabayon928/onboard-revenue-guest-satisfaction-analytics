{{ config(materialized='view', schema='intermediate') }}

with events as (
    select * from {{ ref('int_financial_events') }}
), sales as (
    select * from {{ ref('int_financial_lifecycle') }}
), bad_fields as (
    select event_id, 'event_field_policy' as violation
    from events
    where currency is distinct from 'USD' or money_unit is distinct from 'dollars'
        or status not in ('completed', 'pending', 'cancelled')
        or event_type not in ('sale', 'void', 'refund', 'adjustment')
        or discount_amount is null or tax_amount is null or refund_amount is null
        or net_adjustment is null or cogs_delta is null or other_variable_cost is null
        or (event_type = 'sale' and (
            receipt_id is null or sale_line_id is null or purchase_at is null
            or quantity is null or quantity <= 0 or unit_price is null or unit_price < 0
            or unit_cost is null or unit_cost < 0 or service_status_at is null
            or service_status is null
            or service_status not in ('prepaid', 'delivered', 'cancelled', 'unfulfilled')
            or original_sale_line_id is not null or adjustment_authority_ref is not null
            or refund_amount <> 0 or net_adjustment <> 0 or cogs_delta <> 0
            or discount_amount < 0 or discount_amount > sale_gross
            or tax_amount < 0 or other_variable_cost < 0 or booking_value < 0
            or purchase_at > event_at or service_status_at < purchase_at
            or (service_status in ('cancelled', 'unfulfilled') and reason_code is null)
        ))
        or (event_type <> 'sale' and (
            receipt_id is not null or sale_line_id is not null or purchase_at is not null
            or quantity is not null or unit_price is not null or unit_cost is not null
            or booking_value is not null or service_status_at is not null
            or reason_code is null or btrim(reason_code) = '' or discount_amount <> 0
        ))
        or (event_type = 'void' and (
            original_sale_line_id is null or adjustment_authority_ref is not null
            or service_status is not null or refund_amount <> 0 or net_adjustment <> 0
            or tax_amount <> 0 or cogs_delta <> 0 or other_variable_cost <> 0
        ))
        or (event_type = 'refund' and (
            original_sale_line_id is null or adjustment_authority_ref is not null
            or service_status is not null or refund_amount < 0 or net_adjustment <> 0
            or tax_amount > 0 or cogs_delta > 0 or other_variable_cost > 0
            or (refund_amount = 0 and tax_amount = 0)
        ))
        or (event_type = 'adjustment' and (
            adjustment_authority_ref is null or btrim(adjustment_authority_ref) = ''
            or refund_amount <> 0
            or (net_adjustment = 0 and tax_amount = 0 and cogs_delta = 0 and other_variable_cost = 0)
            or (original_sale_line_id is not null and service_status is not null)
            or (original_sale_line_id is null and service_status is distinct from 'delivered')
        ))
), bad_links as (
    select e.event_id, 'original_sale_link' as violation
    from events as e
    left join sales as s on e.original_sale_line_id = s.sale_line_id
    where e.original_sale_line_id is not null and (
        s.sale_line_id is null or s.status <> 'completed' or e.event_at < s.event_at
        or e.guest_id is distinct from s.guest_id or e.sailing_id is distinct from s.sailing_id
        or e.product_id is distinct from s.product_id or e.venue_id is distinct from s.venue_id
        or e.service_date is distinct from s.service_date
    )
), bad_balances as (
    select event_id, 'lifecycle_balance' as violation from sales
    where void_count > 1 or (void_count > 0 and monetary_count > 0)
        or refunded - negative_adjustments > sale_gross - discount_amount
        or refunded_tax - negative_tax_adjustments > tax_amount
        or reversed_cogs - negative_cogs_adjustments > sale_cogs
        or reversed_variable - negative_variable_adjustments > other_variable_cost
        or (recognition_state in ('cancelled', 'unfulfilled') and (
            refunded <> sale_gross - discount_amount or refunded_tax <> tax_amount
            or negative_adjustments <> 0
        ))
), bad_adjustments as (
    select e.event_id, 'undelivered_adjustment' as violation
    from events as e
    join sales as s on e.original_sale_line_id = s.sale_line_id
    where e.event_type = 'adjustment' and e.status = 'completed'
        and s.recognition_state in ('cancelled', 'unfulfilled', 'voided', 'not_completed')
), duplicate_sales as (
    select min(event_id) as event_id, 'duplicate_sale_line' as violation
    from sales group by sale_line_id having count(*) > 1
), duplicate_events as (
    select event_id, 'duplicate_event' as violation
    from events group by event_id having count(*) > 1
)
select * from bad_fields
union all select * from bad_links
union all select * from bad_balances
union all select * from bad_adjustments
union all select * from duplicate_sales
union all select * from duplicate_events
