{{ config(
    pre_hook="{{ prepare_stage('ships') }}",
    post_hook="{{ audit_stage('ships') }}",
    indexes=[{'columns': ['ship_id']}]
) }}
-- depends_on: {{ source('raw', 'ships') }}

select
    ship_id,
    name,
    lower_berths,
    max_capacity,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
