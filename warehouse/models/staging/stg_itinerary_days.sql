{{ config(
    pre_hook="{{ prepare_stage('itinerary_days') }}",
    post_hook="{{ audit_stage('itinerary_days') }}",
    indexes=[{'columns': ['sailing_id', 'operational_date']}]
) }}
-- depends_on: {{ source('raw', 'itinerary_days') }}
-- depends_on: {{ ref('stg_sailings') }}
-- depends_on: {{ ref('stg_itineraries') }}

select
    sailing_id,
    operational_date,
    day_number,
    day_type,
    port,
    local_utc_offset_minutes,
    eligible_cruise_day,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
