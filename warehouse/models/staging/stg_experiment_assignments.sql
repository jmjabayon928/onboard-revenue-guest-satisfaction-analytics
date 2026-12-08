{{ config(
    pre_hook="{{ prepare_stage('experiment_assignments') }}",
    post_hook="{{ audit_stage('experiment_assignments') }}",
    indexes=[{'columns': ['instance_id', 'assignment_unit_id']}]
) }}
-- depends_on: {{ source('raw', 'experiment_assignments') }}
-- depends_on: {{ ref('stg_promotion_eligibility') }}
-- depends_on: {{ ref('stg_promotion_instances') }}

select
    instance_id,
    assignment_unit_id,
    assigned_at,
    arm,
    method,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
