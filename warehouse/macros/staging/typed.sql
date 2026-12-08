{# Cast validated raw strings using the certified source field types. #}
{% macro typed_source(entity) %}
    {% if entity == 'ships' %}
        select
            r.ship_id::text as ship_id,
            r.name::text as name,
            r.lower_berths::integer as lower_berths,
            r.max_capacity::integer as max_capacity,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'ships') }} as r
    {% elif entity == 'itineraries' %}
        select
            r.itinerary_id::text as itinerary_id,
            r.region::text as region,
            r.nights::integer as nights,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'itineraries') }} as r
    {% elif entity == 'sailings' %}
        select
            r.sailing_id::text as sailing_id,
            r.ship_id::text as ship_id,
            r.itinerary_id::text as itinerary_id,
            r.embark_date::date as embark_date,
            r.debark_date::date as debark_date,
            r.planned_guest_count::integer as planned_guest_count,
            r.actual_guest_count::integer as actual_guest_count,
            r.status::text as status,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version,
            r.embark_at::timestamptz as embark_at,
            r.debark_at::timestamptz as debark_at
        from {{ source('raw', 'sailings') }} as r
    {% elif entity == 'itinerary_days' %}
        select
            r.sailing_id::text as sailing_id,
            r.operational_date::date as operational_date,
            r.day_number::integer as day_number,
            r.day_type::text as day_type,
            r.port::text as port,
            r.local_utc_offset_minutes::integer as local_utc_offset_minutes,
            r.eligible_cruise_day::boolean as eligible_cruise_day,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'itinerary_days') }} as r
    {% elif entity == 'guests' %}
        select
            r.guest_id::text as guest_id,
            r.age_band::text as age_band,
            r.country_code::text as country_code,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'guests') }} as r
    {% elif entity == 'guest_loyalty_history' %}
        select
            r.loyalty_event_id::text as loyalty_event_id,
            r.guest_id::text as guest_id,
            r.tier::text as tier,
            r.effective_from::timestamptz as effective_from,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'guest_loyalty_history') }} as r
    {% elif entity == 'guest_sailings' %}
        select
            r.guest_id::text as guest_id,
            r.sailing_id::text as sailing_id,
            r.cabin_category::text as cabin_category,
            r.party_type::text as party_type,
            r.booking_channel::text as booking_channel,
            r.booking_date::date as booking_date,
            r.eligible_from::date as eligible_from,
            r.eligible_to_exclusive::date as eligible_to_exclusive,
            r.booking_status::text as booking_status,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'guest_sailings') }} as r
    {% elif entity == 'venues' %}
        select
            r.venue_id::text as venue_id,
            r.ship_id::text as ship_id,
            r.name::text as name,
            r.revenue_center::text as revenue_center,
            r.effective_from::date as effective_from,
            r.effective_to_exclusive::date as effective_to_exclusive,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'venues') }} as r
    {% elif entity == 'products' %}
        select
            r.product_id::text as product_id,
            r.name::text as name,
            r.revenue_center::text as revenue_center,
            r.venue_id::text as venue_id,
            r.unit_price::numeric(18,2) as unit_price,
            r.unit_cost::numeric(18,2) as unit_cost,
            r.commercial_model::text as commercial_model,
            r.recognition_rate::numeric(38,18) as recognition_rate,
            r.effective_from::date as effective_from,
            r.effective_to_exclusive::date as effective_to_exclusive,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'products') }} as r
    {% elif entity == 'venue_operational_events' %}
        select
            r.operation_event_id::text as operation_event_id,
            r.venue_id::text as venue_id,
            r.sailing_id::text as sailing_id,
            r.operational_date::date as operational_date,
            r.start_at::timestamptz as start_at,
            r.end_at::timestamptz as end_at,
            r.available_capacity::integer as available_capacity,
            r.planned_capacity::integer as planned_capacity,
            r.wait_minutes::numeric(38,18) as wait_minutes,
            r.disruption_code::text as disruption_code,
            r.reservations_requested::integer as reservations_requested,
            r.reservations_fulfilled::integer as reservations_fulfilled,
            r.lost_reservations::integer as lost_reservations,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'venue_operational_events') }} as r
    {% elif entity == 'transactions' %}
        select
            r.event_id::text as event_id,
            r.receipt_id::text as receipt_id,
            r.sale_line_id::text as sale_line_id,
            r.original_sale_line_id::text as original_sale_line_id,
            r.guest_id::text as guest_id,
            r.sailing_id::text as sailing_id,
            r.product_id::text as product_id,
            r.venue_id::text as venue_id,
            r.purchase_at::timestamptz as purchase_at,
            r.event_at::timestamptz as event_at,
            r.service_date::date as service_date,
            r.posting_date::date as posting_date,
            r.quantity::numeric(38,18) as quantity,
            r.unit_price::numeric as unit_price,
            r.discount_amount::numeric as discount_amount,
            r.tax_amount::numeric as tax_amount,
            r.unit_cost::numeric as unit_cost,
            r.other_variable_cost::numeric as other_variable_cost,
            r.booking_value::numeric as booking_value,
            r.currency::text as currency,
            r.channel::text as channel,
            r.status::text as status,
            r.event_type::text as event_type,
            r.service_status::text as service_status,
            r.money_unit::text as money_unit,
            r.reason_code::text as reason_code,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version,
            r.refund_amount::numeric as refund_amount,
            r.net_adjustment::numeric as net_adjustment,
            r.cogs_delta::numeric as cogs_delta,
            r.service_status_at::timestamptz as service_status_at,
            r.adjustment_authority_ref::text as adjustment_authority_ref
        from {{ source('raw', 'transactions') }} as r
    {% elif entity == 'campaigns' %}
        select
            r.campaign_id::text as campaign_id,
            r.objective::text as objective,
            r.channel::text as channel,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'campaigns') }} as r
    {% elif entity == 'promotions' %}
        select
            r.promotion_id::text as promotion_id,
            r.campaign_id::text as campaign_id,
            r.offer_name::text as offer_name,
            r.discount_rate::numeric(38,18) as discount_rate,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'promotions') }} as r
    {% elif entity == 'promotion_instances' %}
        select
            r.instance_id::text as instance_id,
            r.promotion_id::text as promotion_id,
            r.ship_id::text as ship_id,
            r.sailing_id::text as sailing_id,
            r.venue_id::text as venue_id,
            r.assignment_unit::text as assignment_unit,
            r.eligibility_cutoff_at::timestamptz as eligibility_cutoff_at,
            r.window_start_at::timestamptz as window_start_at,
            r.window_end_at::timestamptz as window_end_at,
            r.evaluation_start_at::timestamptz as evaluation_start_at,
            r.evaluation_end_at::timestamptz as evaluation_end_at,
            r.outcome_definition::text as outcome_definition,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'promotion_instances') }} as r
    {% elif entity == 'promotion_eligibility' %}
        select
            r.instance_id::text as instance_id,
            r.guest_id::text as guest_id,
            r.sailing_id::text as sailing_id,
            r.assignment_unit_id::text as assignment_unit_id,
            r.eligibility_at::timestamptz as eligibility_at,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'promotion_eligibility') }} as r
    {% elif entity == 'experiment_assignments' %}
        select
            r.instance_id::text as instance_id,
            r.assignment_unit_id::text as assignment_unit_id,
            r.assigned_at::timestamptz as assigned_at,
            r.arm::text as arm,
            r.method::text as method,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'experiment_assignments') }} as r
    {% elif entity == 'campaign_exposures' %}
        select
            r.exposure_event_id::text as exposure_event_id,
            r.instance_id::text as instance_id,
            r.guest_id::text as guest_id,
            r.sailing_id::text as sailing_id,
            r.event_at::timestamptz as event_at,
            r.event_type::text as event_type,
            r.channel::text as channel,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'campaign_exposures') }} as r
    {% elif entity == 'promotion_redemptions' %}
        select
            r.redemption_id::text as redemption_id,
            r.instance_id::text as instance_id,
            r.guest_id::text as guest_id,
            r.sailing_id::text as sailing_id,
            r.sale_line_id::text as sale_line_id,
            r.redeemed_at::timestamptz as redeemed_at,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'promotion_redemptions') }} as r
    {% elif entity == 'campaign_costs' %}
        select
            r.cost_id::text as cost_id,
            r.campaign_id::text as campaign_id,
            r.instance_id::text as instance_id,
            r.cost_amount::numeric(18,2) as cost_amount,
            r.currency::text as currency,
            r.posting_date::date as posting_date,
            r.allocation_rule::text as allocation_rule,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'campaign_costs') }} as r
    {% elif entity == 'surveys' %}
        select
            r.response_id::text as response_id,
            r.guest_id::text as guest_id,
            r.sailing_id::text as sailing_id,
            r.recommendation_score::integer as recommendation_score,
            r.overall_csat::integer as overall_csat,
            r.received_at::timestamptz as received_at,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'surveys') }} as r
    {% elif entity == 'venue_ratings' %}
        select
            r.response_id::text as response_id,
            r.venue_id::text as venue_id,
            r.csat::integer as csat,
            r.issue_category::text as issue_category,
            r.issue_severity::text as issue_severity,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version,
            r.rated_service_date::date as rated_service_date
        from {{ source('raw', 'venue_ratings') }} as r
    {% elif entity == 'budget' %}
        select
            r.month::date as month,
            r.ship_id::text as ship_id,
            r.revenue_center::text as revenue_center,
            r.budget_version::text as budget_version,
            r.version_type::text as version_type,
            r.issue_date::date as issue_date,
            r.approved_amount::numeric(18,2) as approved_amount,
            r.currency::text as currency,
            r.allocation_driver::text as allocation_driver,
            r.source_system::text as source_system,
            r.batch_id::text as batch_id,
            r.source_row_number::integer as source_row_number,
            r.schema_version::text as schema_version
        from {{ source('raw', 'budget') }} as r
    {% else %}
        {{ exceptions.raise_compiler_error('Unknown staging entity: ' ~ entity) }}
    {% endif %}
{% endmacro %}
