{{ config(
    pre_hook="{{ prepare_stage('budget') }}",
    post_hook="{{ audit_stage('budget') }}",
    indexes=[{'columns': ['month', 'ship_id', 'revenue_center', 'budget_version']}]
) }}
-- depends_on: {{ source('raw', 'budget') }}
-- depends_on: {{ ref('stg_ships') }}

select
    month,
    ship_id,
    revenue_center,
    budget_version,
    version_type,
    issue_date,
    approved_amount,
    currency,
    allocation_driver,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
