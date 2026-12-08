{{ config(
    pre_hook="{{ prepare_stage('guests') }}",
    post_hook="{{ audit_stage('guests') }}",
    indexes=[{'columns': ['guest_id']}]
) }}
-- depends_on: {{ source('raw', 'guests') }}

select
    guest_id,
    age_band,
    country_code,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
