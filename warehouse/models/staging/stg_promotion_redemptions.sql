{{ config(
    pre_hook="{{ prepare_stage('promotion_redemptions') }}",
    post_hook="{{ audit_stage('promotion_redemptions') }}",
    indexes=[{'columns': ['redemption_id']}]
) }}
-- depends_on: {{ source('raw', 'promotion_redemptions') }}
-- depends_on: {{ ref('stg_promotion_eligibility') }}
-- depends_on: {{ ref('stg_transactions') }}
-- depends_on: {{ ref('stg_promotion_instances') }}

select
    redemption_id,
    instance_id,
    guest_id,
    sailing_id,
    sale_line_id,
    redeemed_at,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
