{{ config(
    pre_hook="{{ prepare_stage('itineraries') }}",
    post_hook="{{ audit_stage('itineraries') }}",
    indexes=[{'columns': ['itinerary_id']}]
) }}
-- depends_on: {{ source('raw', 'itineraries') }}

select
    itinerary_id,
    region,
    nights,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
