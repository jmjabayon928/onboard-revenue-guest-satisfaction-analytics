{{ config(
    pre_hook="{{ prepare_stage('campaign_exposures') }}",
    post_hook="{{ audit_stage('campaign_exposures') }}",
    indexes=[{'columns': ['exposure_event_id']}]
) }}
-- depends_on: {{ source('raw', 'campaign_exposures') }}
-- depends_on: {{ ref('stg_promotion_eligibility') }}
-- depends_on: {{ ref('stg_experiment_assignments') }}
-- depends_on: {{ ref('stg_promotion_instances') }}

select
    exposure_event_id,
    instance_id,
    guest_id,
    sailing_id,
    event_at,
    event_type,
    channel,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
