{{ config(
    pre_hook="{{ prepare_stage('promotion_instances') }}",
    post_hook="{{ audit_stage('promotion_instances') }}",
    indexes=[{'columns': ['instance_id']}]
) }}
-- depends_on: {{ source('raw', 'promotion_instances') }}
-- depends_on: {{ ref('stg_promotions') }}
-- depends_on: {{ ref('stg_ships') }}
-- depends_on: {{ ref('stg_sailings') }}
-- depends_on: {{ ref('stg_venues') }}
-- depends_on: {{ ref('stg_itinerary_days') }}

select
    instance_id,
    promotion_id,
    ship_id,
    sailing_id,
    venue_id,
    assignment_unit,
    eligibility_cutoff_at,
    window_start_at,
    window_end_at,
    evaluation_start_at,
    evaluation_end_at,
    outcome_definition,
    source_system,
    batch_id,
    source_row_number,
    schema_version
from pg_temp.aurelia_stage_work
where reject_rule is null
