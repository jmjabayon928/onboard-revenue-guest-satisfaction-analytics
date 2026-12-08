{{ config(materialized='table', schema='intermediate') }}

with candidates as (
    select s.*, g.guest_key, g.sailing_key, g.ship_key, g.embark_guest_version_key,
        g.embark_loyalty_tier_key, g.cabin_category_key, g.party_type_key, g.channel_key,
        g.debark_at, g.embark_at, g.eligible_from, g.eligible_to_exclusive,
        case
            when g.guest_key is null or g.eligible is distinct from true then 'ineligible'
            when s.recommendation_score not between 0 and 10
                or s.overall_csat not between 1 and 5 then 'invalid_score'
            when s.received_at < g.debark_at then 'premature'
            when {{ utc_date('s.received_at') }} > {{ cutoff_date() }} then 'after_cutoff'
            else 'valid'
        end as selection_state
    from {{ ref('stg_surveys') }} as s
    left join {{ ref('int_guest_sailing') }} as g
        on s.guest_id = g.guest_id and s.sailing_id = g.sailing_id
), ranked as (
    select *,
        row_number() over (
            partition by guest_id, sailing_id, selection_state
            order by received_at, response_id
        ) as response_rank
    from candidates
)
select *, selection_state = 'valid' and response_rank = 1 as is_canonical
from ranked
