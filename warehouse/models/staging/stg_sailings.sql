{{ config(
    pre_hook="{{ prepare_stage('sailings') }}",
    post_hook="{{ audit_stage('sailings') }}",
    indexes=[{'columns': ['sailing_id']}]
) }}
-- depends_on: {{ source('raw', 'sailings') }}
-- depends_on: {{ ref('stg_ships') }}
-- depends_on: {{ ref('stg_itineraries') }}
-- depends_on: {{ ref('stg_guests') }}
-- depends_on: {{ source('raw', 'guest_sailings') }}

select
    sailing_id,
    ship_id,
    itinerary_id,
    embark_date,
    debark_date,
    planned_guest_count,
    actual_guest_count,
    status,
    source_system,
    batch_id,
    source_row_number,
    schema_version,
    embark_at,
    debark_at
from pg_temp.aurelia_stage_work
where reject_rule is null
