{{ config(materialized='table', schema='marts') }}

select distinct
    {{ analytics_key(["budget_version", "version_type", "issue_date"]) }} as budget_version_key,
    budget_version, version_type, issue_date
from {{ ref('stg_budget') }}
