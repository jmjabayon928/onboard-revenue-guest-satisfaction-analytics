{{ config(
    pre_hook="{{ prepare_stage('campaigns') }}",
    post_hook="{{ audit_stage('campaigns') }}",
    indexes=[{'columns': ['campaign_id']}]
) }}
-- depends_on: {{ source('raw', 'campaigns') }}

select
    campaign_id,
    objective,
    channel,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
