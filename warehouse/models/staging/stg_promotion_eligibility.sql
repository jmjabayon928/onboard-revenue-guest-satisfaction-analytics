{{ config(
    pre_hook="{{ prepare_stage('promotion_eligibility') }}",
    post_hook="{{ audit_stage('promotion_eligibility') }}",
    indexes=[{'columns': ['instance_id', 'guest_id', 'sailing_id']},
             {'columns': ['instance_id', 'assignment_unit_id']}]
) }}
-- depends_on: {{ source('raw', 'promotion_eligibility') }}
-- depends_on: {{ ref('stg_promotion_instances') }}
-- depends_on: {{ ref('stg_guest_sailings') }}

select
    instance_id,
    guest_id,
    sailing_id,
    assignment_unit_id,
    eligibility_at,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
