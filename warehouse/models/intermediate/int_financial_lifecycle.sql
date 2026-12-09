{{ config(materialized='table', schema='intermediate', indexes=[{'columns': ['sale_line_id']}]) }}

with linked as (
    select original_sale_line_id,
        count(*) filter (where event_type = 'void') as void_count,
        count(*) filter (where event_type in ('refund', 'adjustment')) as monetary_count,
        sum(refund_amount) filter (where event_type = 'refund') as refunded,
        sum(-tax_amount) filter (where event_type = 'refund') as refunded_tax,
        sum(-cogs_delta) filter (where event_type = 'refund') as reversed_cogs,
        sum(-other_variable_cost) filter (where event_type = 'refund') as reversed_variable,
        sum(case when event_type = 'adjustment' then least(net_adjustment, 0) else 0 end)
            as negative_adjustments,
        sum(case when event_type = 'adjustment' then least(tax_amount, 0) else 0 end)
            as negative_tax_adjustments,
        sum(case when event_type = 'adjustment' then least(cogs_delta, 0) else 0 end)
            as negative_cogs_adjustments,
        sum(case when event_type = 'adjustment' then least(other_variable_cost, 0) else 0 end)
            as negative_variable_adjustments
    from {{ ref('int_financial_events') }}
    where status = 'completed' and original_sale_line_id is not null
    group by original_sale_line_id
)
select s.*,
    coalesce(l.void_count, 0) as void_count,
    coalesce(l.monetary_count, 0) as monetary_count,
    round(coalesce(l.refunded, 0), 2) as refunded,
    round(coalesce(l.refunded_tax, 0), 2) as refunded_tax,
    round(coalesce(l.reversed_cogs, 0), 2) as reversed_cogs,
    round(coalesce(l.reversed_variable, 0), 2) as reversed_variable,
    round(coalesce(l.negative_adjustments, 0), 2) as negative_adjustments,
    round(coalesce(l.negative_tax_adjustments, 0), 2) as negative_tax_adjustments,
    round(coalesce(l.negative_cogs_adjustments, 0), 2) as negative_cogs_adjustments,
    round(coalesce(l.negative_variable_adjustments, 0), 2) as negative_variable_adjustments,
    case
        when s.status <> 'completed' then 'not_completed'
        when coalesce(l.void_count, 0) > 0 then 'voided'
        when {{ utc_date('s.service_status_at') }} > {{ cutoff_date() }} then 'prepaid'
        when s.service_status = 'delivered' and s.service_date > {{ cutoff_date() }} then 'prepaid'
        else s.service_status
    end as recognition_state
from {{ ref('int_financial_events') }} as s
left join linked as l on s.sale_line_id = l.original_sale_line_id
where s.event_type = 'sale'
