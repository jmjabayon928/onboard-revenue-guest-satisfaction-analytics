{{ config(materialized='table', schema='marts') }}

with dates as (
    select embark_date as d from {{ ref('stg_sailings') }}
    union all select debark_date from {{ ref('stg_sailings') }}
    union all select operational_date from {{ ref('stg_itinerary_days') }}
    union all select booking_date from {{ ref('stg_guest_sailings') }}
    union all select {{ utc_date('purchase_at') }} from {{ ref('stg_transactions') }}
    union all select service_date from {{ ref('stg_transactions') }}
    union all select posting_date from {{ ref('stg_transactions') }}
    union all select {{ utc_date('received_at') }} from {{ ref('stg_surveys') }}
    union all select month from {{ ref('stg_budget') }}
    union all select issue_date from {{ ref('stg_budget') }}
), bounds as (
    select min(d) as first_date, max(d) as last_date from dates
)
select
    to_char(d, 'YYYY-MM-DD') as date_key,
    d::date as operational_date,
    date_trunc('month', d)::date as calendar_month,
    extract(year from d)::integer as calendar_year
from bounds
cross join lateral generate_series(first_date::timestamp, last_date::timestamp, interval '1 day') as t(d)
