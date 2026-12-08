{{ config(
    pre_hook="{{ prepare_stage('campaign_costs') }}",
    post_hook="{{ audit_stage('campaign_costs') }}",
    indexes=[{'columns': ['cost_id']}]
) }}
-- depends_on: {{ source('raw', 'campaign_costs') }}
-- depends_on: {{ ref('stg_campaigns') }}
-- depends_on: {{ ref('stg_promotion_instances') }}
-- depends_on: {{ ref('stg_promotions') }}

select
    cost_id,
    campaign_id,
    instance_id,
    cost_amount,
    currency,
    posting_date,
    allocation_rule,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
