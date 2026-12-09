{{ config(materialized='table', schema='intermediate') }}

select
    month, {{ analytics_key(["ship_id"]) }} as ship_key, {{ analytics_key(["revenue_center"]) }} as revenue_center_key,
    {{ analytics_key(["budget_version", "version_type", "issue_date"]) }} as budget_version_key,
    approved_amount, version_type, issue_date, currency, allocation_driver
from {{ ref('stg_budget') }}
