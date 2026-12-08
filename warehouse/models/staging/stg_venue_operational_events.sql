{{ config(
    pre_hook="{{ prepare_stage('venue_operational_events') }}",
    post_hook="{{ audit_stage('venue_operational_events') }}",
    indexes=[{'columns': ['operation_event_id']}]
) }}
-- depends_on: {{ source('raw', 'venue_operational_events') }}
-- depends_on: {{ ref('stg_venues') }}
-- depends_on: {{ ref('stg_sailings') }}
-- depends_on: {{ ref('stg_itinerary_days') }}

select
    operation_event_id,
    venue_id,
    sailing_id,
    operational_date,
    start_at,
    end_at,
    available_capacity,
    planned_capacity,
    wait_minutes,
    disruption_code,
    reservations_requested,
    reservations_fulfilled,
    lost_reservations,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
