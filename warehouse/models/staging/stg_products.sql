{{ config(
    pre_hook="{{ prepare_stage('products') }}",
    post_hook="{{ audit_stage('products') }}",
    indexes=[{'columns': ['product_id', 'effective_from']}]
) }}
-- depends_on: {{ source('raw', 'products') }}
-- depends_on: {{ ref('stg_venues') }}

select
    product_id,
    name,
    revenue_center,
    venue_id,
    unit_price,
    unit_cost,
    commercial_model,
    recognition_rate,
    effective_from,
    effective_to_exclusive,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
