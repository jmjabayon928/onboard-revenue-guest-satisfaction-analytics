-- Composite and simple business identities must be unique and nonnull.
{% for entity, keys in {
    'ships': ['ship_id'],
    'itineraries': ['itinerary_id'],
    'sailings': ['sailing_id'],
    'itinerary_days': ['sailing_id', 'operational_date'],
    'guests': ['guest_id'],
    'guest_loyalty_history': ['loyalty_event_id'],
    'guest_sailings': ['guest_id', 'sailing_id'],
    'venues': ['venue_id', 'effective_from'],
    'products': ['product_id', 'effective_from'],
    'venue_operational_events': ['operation_event_id'],
    'transactions': ['event_id'],
    'campaigns': ['campaign_id'],
    'promotions': ['promotion_id'],
    'promotion_instances': ['instance_id'],
    'promotion_eligibility': ['instance_id', 'guest_id', 'sailing_id'],
    'experiment_assignments': ['instance_id', 'assignment_unit_id'],
    'campaign_exposures': ['exposure_event_id'],
    'promotion_redemptions': ['redemption_id'],
    'campaign_costs': ['cost_id'],
    'surveys': ['response_id'],
    'venue_ratings': ['response_id', 'venue_id'],
    'budget': ['month', 'ship_id', 'revenue_center', 'budget_version']
}.items() %}
select '{{ entity }}' as source, count(*) as violations
from (
    select {{ keys | join(', ') }}
    from {{ ref('stg_' ~ entity) }}
    group by {{ keys | join(', ') }}
    having count(*) > 1 or {% for key in keys %}{{ key }} is null{% if not loop.last %} or {% endif %}{% endfor %}
) as bad
having count(*) > 0
{% if not loop.last %}union all{% endif %}
{% endfor %}
