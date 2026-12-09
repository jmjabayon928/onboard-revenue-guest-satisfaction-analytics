{{ config(materialized='table', schema='marts') }}

select distinct {{ analytics_key(["issue_category"]) }} as issue_type_key, issue_category
from {{ ref('stg_venue_ratings') }}
where issue_category is not null
