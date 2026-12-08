{{ config(
    pre_hook="{{ prepare_stage('guest_sailings') }}",
    post_hook="{{ audit_stage('guest_sailings') }}",
    indexes=[{'columns': ['guest_id', 'sailing_id']}]
) }}
-- depends_on: {{ source('raw', 'guest_sailings') }}
-- depends_on: {{ ref('stg_guests') }}
-- depends_on: {{ ref('stg_sailings') }}

select
    guest_id,
    sailing_id,
    cabin_category,
    party_type,
    booking_channel,
    booking_date,
    eligible_from,
    eligible_to_exclusive,
    booking_status,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
