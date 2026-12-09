{# Audit inside the same dbt transaction as the typed staging model. #}
{% macro stage_identity(entity, alias) %}
    {% set keys = {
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
    } %}
    jsonb_build_object(
    {% for key in keys[entity] %}
        '{{ key }}', {{ alias }}.{{ key }}{% if not loop.last %}, {% endif %}
    {% endfor %}
    )
{% endmacro %}

{% macro audit_stage(entity) %}
    with issues as (
        select w.*, v.rule_id, v.outcome, v.reason, v.blocking, v.included
        from pg_temp.aurelia_stage_work w
        cross join lateral (
            values
                (w.reject_rule, w.reject_outcome, w.reject_reason, w.publication_blocking, false),
                (case when w.venue_recovered then 'Q3' end, 'corrected',
                    'unique effective product, sailing and ship mapping', false, true),
                (case when w.money_normalized then 'Q6' end, 'corrected',
                    'corroborated integer cents normalized exactly once', false, true)
                {% if entity == 'sailings' %}
                , (case when w.reject_rule is null and w.capacity_recovered then 'Q10' end,
                    'corrected', 'rejected impossible actual count; independently corroborated sailed bookings',
                    false, true)
                {% endif %}
        ) v(rule_id, outcome, reason, blocking, included)
        where v.rule_id is not null
    ),
    saved as (
        insert into control.quality_evidence
            (run_id, build_id, rule_id, source, layer, batch_id, source_row_number,
             outcome, affected_count, expected_injected_count, evidence_reference,
             reason, publication_blocking, unresolved_count, included, business_identity, details)
        select '{{ var("run_id") }}'::uuid, '{{ var("build_id") }}'::uuid,
            i.rule_id, '{{ entity }}', 'staging', i.batch_id, i.source_row_number,
            i.outcome, 1, null,
            '{{ entity }}:' || i.batch_id || ':' || i.source_row_number,
            i.reason, i.blocking, case when i.blocking then 1 else 0 end, i.included,
            {{ stage_identity(entity, 'i') }},
            jsonb_build_object('raw', to_jsonb(r), 'diagnostics', i.diagnostics,
                'staged', case when i.included then to_jsonb(i) -
                    array['reject_rule', 'reject_outcome', 'reject_reason', 'publication_blocking',
                        'venue_recovered', 'money_normalized', 'diagnostics', 'issue', 'rule_id',
                        'outcome', 'reason', 'blocking', 'included', 'capacity_recovered',
                        'capacity_diagnostics'] end)
        from issues i
        join {{ source('raw', entity) }} r on r.batch_id = i.batch_id
            and r.source_row_number::integer = i.source_row_number
        returning 1
    )
    insert into control.staging_counts
        (build_id, source, raw_count, included_count, excluded_count, corrected_included_count)
    select '{{ var("build_id") }}'::uuid, '{{ entity }}',
        count(*), count(*) filter (where reject_rule is null),
        count(*) filter (where reject_rule is not null),
        count(*) filter (where reject_rule is null and (venue_recovered or money_normalized
            {% if entity == 'sailings' %} or capacity_recovered {% endif %}))
    from pg_temp.aurelia_stage_work
{% endmacro %}
