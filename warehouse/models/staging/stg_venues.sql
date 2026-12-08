{{ config(
    pre_hook="{{ prepare_stage('venues') }}",
    post_hook="{{ audit_stage('venues') }}",
    indexes=[{'columns': ['venue_id', 'effective_from']}]
) }}
-- depends_on: {{ source('raw', 'venues') }}
-- depends_on: {{ ref('stg_ships') }}

select
    venue_id,
    ship_id,
    name,
    revenue_center,
    effective_from,
    effective_to_exclusive,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
