with expected as (
    select ship_key, date_trunc('month', service_date_key::date)::date as month,
        sum(net_revenue) as amount
    from {{ ref('fct_transaction_line') }}
    group by 1, 2
), actual as (
    select ship_key, month, sum(net_revenue) as amount
    from {{ ref('mart_financial_recognition_vintage') }}
    group by 1, 2
)
select coalesce(e.ship_key, a.ship_key) as ship_key,
    coalesce(e.month, a.month) as month
from expected e full join actual a using (ship_key, month)
where coalesce(e.amount, 0) <> coalesce(a.amount, 0)
union all
select ship_key, month from {{ ref('mart_financial_recognition_vintage') }}
where available_month < month or available_month > date_trunc('month', {{ cutoff_date() }})::date
    or net_revenue is null
