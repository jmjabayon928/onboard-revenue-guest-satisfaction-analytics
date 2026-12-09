{{ config(materialized='table', schema='marts') }}

-- Change records, not snapshots: a delivered original activates only when
-- its sale, service date and recorded outcome are available. A later void
-- reverses that activation at the void's own availability, not retroactively.
with originals as (
    select sale_line_id,
        greatest(posting_date, {{ utc_date('event_at') }}, service_date,
            {{ utc_date('service_status_at') }}) as activation_date
    from {{ ref('int_financial_lifecycle') }}
    where status = 'completed' and service_status = 'delivered'
), voids as (
    select original_sale_line_id,
        min(greatest(posting_date, {{ utc_date('event_at') }})) as void_date
    from {{ ref('int_financial_posting') }}
    where event_type = 'void'
    group by original_sale_line_id
), amounts as (
    select p.event_id, p.sailing_id, p.service_date,
        greatest(p.posting_date, {{ utc_date('p.event_at') }}, p.service_date,
            o.activation_date) as available_date,
        v.void_date,
        (p.gross_sales - p.discount_amount - p.refund_amount
            + p.net_adjustment)::numeric(18,2) as amount
    from {{ ref('int_financial_posting') }} as p
    left join originals as o
        on coalesce(p.original_sale_line_id, p.sale_line_id) = o.sale_line_id
    left join voids as v on o.sale_line_id = v.original_sale_line_id
    where p.event_type in ('sale', 'refund', 'adjustment')
        and (o.sale_line_id is not null or (
            p.event_type = 'adjustment' and p.original_sale_line_id is null
            and p.recognition_state = 'delivered'
        ))
), changes as (
    select sailing_id, service_date, available_date, amount
    from amounts
    where available_date <= {{ cutoff_date() }}
        and (void_date is null or available_date < void_date)
    union all
    select sailing_id, service_date, void_date, -amount
    from amounts
    where available_date < void_date and void_date <= {{ cutoff_date() }}
)
select s.ship_key, date_trunc('month', c.service_date)::date as month,
    date_trunc('month', c.available_date)::date as available_month,
    sum(c.amount)::numeric(18,2) as net_revenue
from changes as c
join {{ ref('dim_sailing') }} as s on s.sailing_id = c.sailing_id
group by 1, 2, 3
