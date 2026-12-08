{{ config(
    pre_hook="{{ prepare_stage('promotions') }}",
    post_hook="{{ audit_stage('promotions') }}",
    indexes=[{'columns': ['promotion_id']}]
) }}
-- depends_on: {{ source('raw', 'promotions') }}
-- depends_on: {{ ref('stg_campaigns') }}

select
    promotion_id,
    campaign_id,
    offer_name,
    discount_rate,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
