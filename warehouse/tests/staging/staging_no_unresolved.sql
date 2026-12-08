{% for entity in ['ships', 'itineraries', 'sailings', 'itinerary_days', 'guests', 'guest_loyalty_history', 'guest_sailings', 'venues', 'products', 'venue_operational_events', 'transactions', 'campaigns', 'promotions', 'promotion_instances', 'promotion_eligibility', 'experiment_assignments', 'campaign_exposures', 'promotion_redemptions', 'campaign_costs', 'surveys', 'venue_ratings', 'budget'] %}
-- depends_on: {{ ref('stg_' ~ entity) }}
{% endfor %}
select rule_id, source, batch_id, source_row_number, reason
from control.quality_evidence
where build_id = '{{ var("build_id") }}'::uuid
    and (publication_blocking or unresolved_count <> 0)
