{{ config(materialized='view', schema='intermediate') }}

select * from {{ ref('stg_venue_operational_events') }}
where operational_date <= {{ cutoff_date() }}
