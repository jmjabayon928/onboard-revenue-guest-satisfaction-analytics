{{ config(
    pre_hook="{{ prepare_stage('surveys') }}",
    post_hook="{{ audit_stage('surveys') }}",
    indexes=[{'columns': ['response_id']}]
) }}
-- depends_on: {{ source('raw', 'surveys') }}
-- depends_on: {{ ref('stg_guest_sailings') }}
-- depends_on: {{ ref('stg_sailings') }}

select
    response_id,
    guest_id,
    sailing_id,
    recommendation_score,
    overall_csat,
    received_at,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
