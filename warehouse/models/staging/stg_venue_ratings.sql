{{ config(
    pre_hook="{{ prepare_stage('venue_ratings') }}",
    post_hook="{{ audit_stage('venue_ratings') }}",
    indexes=[{'columns': ['response_id', 'venue_id']}]
) }}
-- depends_on: {{ source('raw', 'venue_ratings') }}
-- depends_on: {{ ref('stg_surveys') }}
-- depends_on: {{ ref('stg_sailings') }}
-- depends_on: {{ ref('stg_venues') }}
-- depends_on: {{ ref('stg_itinerary_days') }}
-- depends_on: {{ ref('stg_guest_sailings') }}

select
    response_id,
    venue_id,
    csat,
    issue_category,
    issue_severity,
    source_system,
    batch_id,
    source_row_number,
    schema_version,
    rated_service_date
from pg_temp.aurelia_stage_work
where reject_rule is null
