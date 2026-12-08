{% for entity in ['ships', 'itineraries', 'sailings', 'itinerary_days', 'guests', 'guest_loyalty_history', 'guest_sailings', 'venues', 'products', 'venue_operational_events', 'transactions', 'campaigns', 'promotions', 'promotion_instances', 'promotion_eligibility', 'experiment_assignments', 'campaign_exposures', 'promotion_redemptions', 'campaign_costs', 'surveys', 'venue_ratings', 'budget'] %}
-- depends_on: {{ ref('stg_' ~ entity) }}
{% endfor %}
with expected as (
    select f->>'entity' as source, (f->>'row_count')::bigint as expected_count
    from control.load_runs l
    cross join lateral jsonb_array_elements(l.manifest->'files') f
    where l.run_id = '{{ var("run_id") }}'::uuid
),
excluded as (
    select source, count(distinct (batch_id, source_row_number)) as accounted
    from control.quality_evidence
    where build_id = '{{ var("build_id") }}'::uuid and not included
    group by source
),
counts as (
    select * from control.staging_counts where build_id = '{{ var("build_id") }}'::uuid
)
select coalesce(e.source, c.source) as source, e.expected_count,
    c.raw_count, c.included_count, c.excluded_count, x.accounted
from expected e
full outer join counts c using (source)
left join excluded x on x.source = coalesce(e.source, c.source)
where e.expected_count is distinct from c.raw_count
    or c.included_count + c.excluded_count is distinct from c.raw_count
    or coalesce(x.accounted, 0) is distinct from c.excluded_count
    or c.corrected_included_count > c.included_count
