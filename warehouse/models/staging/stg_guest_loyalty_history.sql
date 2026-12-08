{{ config(
    pre_hook="{{ prepare_stage('guest_loyalty_history') }}",
    post_hook="{{ audit_stage('guest_loyalty_history') }}",
    indexes=[{'columns': ['loyalty_event_id']}]
) }}
-- depends_on: {{ source('raw', 'guest_loyalty_history') }}
-- depends_on: {{ ref('stg_guests') }}

select
    loyalty_event_id,
    guest_id,
    tier,
    effective_from,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
