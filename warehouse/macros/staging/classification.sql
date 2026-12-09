{# Each source row is classified exactly once. Business-invalid rows remain raw. #}
{% macro prepare_stage(entity) %}
    create temporary table aurelia_stage_work on commit drop as
    {% if entity == 'transactions' %}
        {{ transaction_stage_work() }}
    {% else %}
        {{ ordinary_stage_work(entity) }}
    {% endif %}
{% endmacro %}

{% macro ordinary_stage_work(entity) %}
    with typed as materialized (
        {% if entity == 'sailings' %}
            {{ sailing_capacity_source() }}
        {% else %}
            {{ typed_source(entity) }}
        {% endif %}
    ),
    assessed as (
        select t.*,
            case
                {% if entity == 'ships' %}
                    when count(*) over (partition by t.ship_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when t.lower_berths <= 0 or t.max_capacity < t.lower_berths then 'Q10|rejected|0|invalid physical ship capacity'
                {% elif entity == 'itineraries' %}
                    when count(*) over (partition by t.itinerary_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not ((t.region = 'Caribbean' and t.nights = 7) or (t.region = 'Bahamas' and t.nights = 4) or (t.region = 'Alaska' and t.nights = 7)) then 'Q8|quarantined|0|invalid itinerary length or region'
                {% elif entity == 'sailings' %}
                    when count(*) over (partition by t.sailing_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_ships') }} as p where p.ship_id = t.ship_id) then 'Q7|quarantined|0|unresolved ships reference'
                    when not exists (select 1 from {{ ref('stg_itineraries') }} as p where p.itinerary_id = t.itinerary_id) then 'Q7|quarantined|0|unresolved itineraries reference'
                    when t.planned_guest_count < 0 or t.actual_guest_count < 0
            or exists (select 1 from {{ ref('stg_ships') }} p where p.ship_id = t.ship_id
                and greatest(t.planned_guest_count, t.actual_guest_count) > p.max_capacity) then 'Q10|rejected|1|invalid planned capacity or actual count without independent booking proof'
                    when t.embark_date >= t.debark_date or t.embark_at >= t.debark_at
            or exists (select 1 from {{ ref('stg_itineraries') }} p
                where p.itinerary_id = t.itinerary_id and (
                    t.debark_date - t.embark_date <> p.nights
                    or (p.region = 'Alaska' and (t.ship_id <> 'horizon'
                        or extract(month from t.embark_date) not between 5 and 9
                        or extract(month from t.debark_date) not between 5 and 9)))) then 'Q8|quarantined|0|invalid sailing chronology or itinerary length'
                    when exists (select 1 from typed p where p.ship_id = t.ship_id
            and p.sailing_id <> t.sailing_id and p.embark_at < t.debark_at
            and t.embark_at < p.debark_at) then 'Q8|quarantined|1|overlapping sailings on one ship'
                    when t.status is not null and t.status not in ('scheduled', 'completed', 'cancelled') then 'Q7|quarantined|1|invalid status code'
                {% elif entity == 'itinerary_days' %}
                    when count(*) over (partition by t.sailing_id, t.operational_date) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_sailings') }} as p where p.sailing_id = t.sailing_id) then 'Q7|quarantined|0|unresolved sailings reference'
                    when t.local_utc_offset_minutes not between -840 and 840
            or (t.day_type = 'port' and t.port is null)
            or exists (select 1 from {{ ref('stg_sailings') }} p where p.sailing_id = t.sailing_id and (
                t.operational_date not between p.embark_date and p.debark_date
                or t.day_number <> t.operational_date - p.embark_date
                or t.eligible_cruise_day <> (t.operational_date < p.debark_date)
                or (t.operational_date = p.embark_date and (t.day_type <> 'embark'
                    or ((p.embark_at at time zone 'UTC') + t.local_utc_offset_minutes * interval '1 minute')::date
                       <> t.operational_date))
                or (t.operational_date = p.debark_date and (t.day_type <> 'debark'
                    or ((p.debark_at at time zone 'UTC') + t.local_utc_offset_minutes * interval '1 minute')::date
                       <> t.operational_date))
                or (t.operational_date > p.embark_date and t.operational_date < p.debark_date
                    and t.day_type not in ('sea', 'port')))) then 'Q8|quarantined|0|invalid itinerary-day date, role or local clock'
                    when t.day_type is not null and t.day_type not in ('embark', 'sea', 'port', 'debark') then 'Q7|quarantined|1|invalid day_type code'
                {% elif entity == 'guests' %}
                    when count(*) over (partition by t.guest_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                {% elif entity == 'guest_loyalty_history' %}
                    when count(*) over (partition by t.loyalty_event_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_guests') }} as p where p.guest_id = t.guest_id) then 'Q7|quarantined|0|unresolved guests reference'
                    when t.tier is not null and t.tier not in ('none', 'bronze', 'silver', 'gold', 'platinum') then 'Q7|quarantined|1|invalid tier code'
                {% elif entity == 'guest_sailings' %}
                    when count(*) over (partition by t.guest_id, t.sailing_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_guests') }} as p where p.guest_id = t.guest_id) then 'Q7|quarantined|0|unresolved guests reference'
                    when not exists (select 1 from {{ ref('stg_sailings') }} as p where p.sailing_id = t.sailing_id) then 'Q7|quarantined|0|unresolved sailings reference'
                    when exists (select 1 from {{ ref('stg_sailings') }} p where p.sailing_id = t.sailing_id and (
            t.booking_date > p.embark_date
            or (t.booking_status = 'sailed' and (
                p.status <> 'completed' or t.eligible_from is null or t.eligible_to_exclusive is null
                or t.eligible_from < p.embark_date or t.eligible_to_exclusive > p.debark_date
                or t.eligible_from >= t.eligible_to_exclusive))
            or (t.booking_status <> 'sailed' and (
                t.eligible_from is not null or t.eligible_to_exclusive is not null)))) then 'Q8|quarantined|0|invalid guest booking or eligibility interval'
                    when t.cabin_category is not null and t.cabin_category not in ('interior', 'oceanview', 'balcony', 'suite') then 'Q7|quarantined|1|invalid cabin_category code'
                    when t.party_type is not null and t.party_type not in ('solo', 'couple', 'family', 'group') then 'Q7|quarantined|1|invalid party_type code'
                    when t.booking_status is not null and t.booking_status not in ('booked', 'sailed', 'cancelled', 'no_show') then 'Q7|quarantined|1|invalid booking_status code'
                {% elif entity == 'venues' %}
                    when count(*) over (partition by t.venue_id, t.effective_from) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_ships') }} as p where p.ship_id = t.ship_id) then 'Q7|quarantined|0|unresolved ships reference'
                    when t.effective_to_exclusive <= t.effective_from then 'Q8|quarantined|0|invalid effective interval'
                    when exists (select 1 from typed p where p.venue_id = t.venue_id
            and (p.batch_id, p.source_row_number) <> (t.batch_id, t.source_row_number)
            and p.effective_from < coalesce(t.effective_to_exclusive, 'infinity'::date)
            and t.effective_from < coalesce(p.effective_to_exclusive, 'infinity'::date)) then 'Q7|quarantined|1|ambiguous overlapping venue versions'
                    when t.revenue_center is not null and t.revenue_center not in ('Bars', 'Specialty Dining', 'Spa', 'Retail', 'Shore Excursions', 'Casino', 'Photo', 'Internet', 'Beverage Packages') then 'Q7|quarantined|1|invalid revenue_center code'
                {% elif entity == 'products' %}
                    when count(*) over (partition by t.product_id, t.effective_from) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when t.effective_to_exclusive <= t.effective_from then 'Q8|quarantined|0|invalid product effective interval'
                    when exists (select 1 from typed p where p.product_id = t.product_id
            and (p.batch_id, p.source_row_number) <> (t.batch_id, t.source_row_number)
            and p.effective_from < coalesce(t.effective_to_exclusive, 'infinity'::date)
            and t.effective_from < coalesce(p.effective_to_exclusive, 'infinity'::date)) then 'Q7|quarantined|1|ambiguous overlapping product versions'
                    when t.venue_id is not null and
            (select count(*) from {{ ref('stg_venues') }} p where p.venue_id = t.venue_id
                and p.revenue_center = t.revenue_center and p.effective_from <= t.effective_from and (p.effective_to_exclusive is null or t.effective_from < p.effective_to_exclusive)) <> 1 then 'Q7|quarantined|0|unresolved product venue mapping'
                    when t.unit_price < 0 or t.unit_cost < 0 or t.recognition_rate not between 0 and 1 then 'Q7|quarantined|1|invalid catalogue price, cost or recognition rate'
                    when t.revenue_center is not null and t.revenue_center not in ('Bars', 'Specialty Dining', 'Spa', 'Retail', 'Shore Excursions', 'Casino', 'Photo', 'Internet', 'Beverage Packages') then 'Q7|quarantined|1|invalid revenue_center code'
                    when t.commercial_model is not null and t.commercial_model not in ('owned', 'commission', 'concession', 'net_gaming') then 'Q7|quarantined|1|invalid commercial_model code'
                {% elif entity == 'venue_operational_events' %}
                    when count(*) over (partition by t.operation_event_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_sailings') }} as p where p.sailing_id = t.sailing_id) then 'Q7|quarantined|0|unresolved sailings reference'
                    when not exists (select 1 from {{ ref('stg_itinerary_days') }} as p where p.sailing_id = t.sailing_id and p.operational_date = t.operational_date) then 'Q7|quarantined|0|unresolved itinerary_days reference'
                    when (select count(*) from {{ ref('stg_venues') }} v join {{ ref('stg_sailings') }} s on s.ship_id = v.ship_id
             where s.sailing_id = t.sailing_id and v.venue_id = t.venue_id
                 and v.effective_from <= t.operational_date and (v.effective_to_exclusive is null or t.operational_date < v.effective_to_exclusive)) <> 1 then 'Q7|quarantined|0|unresolved effective ship venue'
                    when t.start_at >= t.end_at or exists (
            select 1 from {{ ref('stg_itinerary_days') }} d
            where d.sailing_id = t.sailing_id and d.operational_date = t.operational_date
                and ((t.start_at at time zone 'UTC') + d.local_utc_offset_minutes * interval '1 minute')::date
                    <> t.operational_date) then 'Q8|quarantined|0|invalid operation timestamp chronology'
                    when least(t.available_capacity, t.planned_capacity, t.reservations_requested,
                t.reservations_fulfilled, t.lost_reservations, t.wait_minutes) < 0
            or t.reservations_fulfilled > least(t.available_capacity, t.reservations_requested)
            or t.lost_reservations <> t.reservations_requested - t.reservations_fulfilled then 'Q10|rejected|0|invalid capacity, wait or reservation counts'
                {% elif entity == 'campaigns' %}
                    when count(*) over (partition by t.campaign_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                {% elif entity == 'promotions' %}
                    when count(*) over (partition by t.promotion_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_campaigns') }} as p where p.campaign_id = t.campaign_id) then 'Q7|quarantined|0|unresolved campaigns reference'
                    when t.discount_rate not between 0 and 1 then 'Q7|quarantined|1|invalid promotion discount'
                {% elif entity == 'promotion_instances' %}
                    when count(*) over (partition by t.instance_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_promotions') }} as p where p.promotion_id = t.promotion_id) then 'Q7|quarantined|0|unresolved promotions reference'
                    when not exists (select 1 from {{ ref('stg_ships') }} as p where p.ship_id = t.ship_id) then 'Q7|quarantined|0|unresolved ships reference'
                    when not exists (select 1 from {{ ref('stg_sailings') }} as p where p.sailing_id = t.sailing_id and p.ship_id = t.ship_id) then 'Q7|quarantined|0|unresolved sailing or inconsistent ship'
                    when t.venue_id is not null and
            (select count(*) from {{ ref('stg_venues') }} v
             join {{ ref('stg_sailings') }} s on s.ship_id = v.ship_id
             join {{ ref('stg_itinerary_days') }} d on d.sailing_id = s.sailing_id
                 and d.operational_date = ((t.window_start_at at time zone 'UTC')
                     + d.local_utc_offset_minutes * interval '1 minute')::date
             where s.sailing_id = t.sailing_id and v.venue_id = t.venue_id
                 and v.effective_from <= d.operational_date and (v.effective_to_exclusive is null or d.operational_date < v.effective_to_exclusive)) <> 1 then 'Q7|quarantined|0|unresolved effective promotion venue'
                    when t.eligibility_cutoff_at > t.window_start_at or t.window_start_at >= t.window_end_at
            or t.evaluation_start_at > t.window_start_at or t.evaluation_end_at < t.window_end_at then 'Q8|quarantined|0|invalid promotion evaluation or eligibility chronology'
                    when t.assignment_unit is not null and t.assignment_unit not in ('guest', 'sailing', 'venue_time') then 'Q7|quarantined|1|invalid assignment_unit code'
                {% elif entity == 'promotion_eligibility' %}
                    when count(*) over (partition by t.instance_id, t.guest_id, t.sailing_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_promotion_instances') }} as p where p.instance_id = t.instance_id and p.sailing_id = t.sailing_id) then 'Q7|quarantined|0|unresolved promotion_instances reference'
                    when not exists (select 1 from {{ ref('stg_guest_sailings') }} as p where p.guest_id = t.guest_id and p.sailing_id = t.sailing_id and p.booking_status = 'sailed') then 'Q7|quarantined|0|unresolved eligible guest-sailing'
                    when exists (select 1 from {{ ref('stg_promotion_instances') }} p where p.instance_id = t.instance_id
            and (t.eligibility_at > p.eligibility_cutoff_at
                or (p.assignment_unit = 'guest' and t.assignment_unit_id <> t.guest_id)
                or (p.assignment_unit = 'sailing' and t.assignment_unit_id <> t.sailing_id))) then 'Q8|quarantined|0|eligibility after cutoff or mismatched assignment unit'
                {% elif entity == 'experiment_assignments' %}
                    when count(*) over (partition by t.instance_id, t.assignment_unit_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_promotion_instances') }} as p where p.instance_id = t.instance_id) then 'Q7|quarantined|0|unresolved promotion_instances reference'
                    when not exists (select 1 from {{ ref('stg_promotion_eligibility') }} as p where p.instance_id = t.instance_id and p.assignment_unit_id = t.assignment_unit_id) then 'Q7|quarantined|0|unresolved preassigned eligibility unit'
                    when exists (select 1 from {{ ref('stg_promotion_instances') }} p where p.instance_id = t.instance_id
            and t.assigned_at >= p.window_start_at)
            or exists (select 1 from {{ ref('stg_promotion_eligibility') }} p where p.instance_id = t.instance_id
                and p.assignment_unit_id = t.assignment_unit_id and p.eligibility_at > t.assigned_at) then 'Q8|quarantined|0|assignment outside pre-exposure chronology'
                    when t.arm is not null and t.arm not in ('treatment', 'control') then 'Q7|quarantined|1|invalid arm code'
                    when t.method is not null and t.method not in ('randomized', 'matched', 'did') then 'Q7|quarantined|1|invalid method code'
                {% elif entity == 'campaign_exposures' %}
                    when count(*) over (partition by t.exposure_event_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_promotion_instances') }} as p where p.instance_id = t.instance_id and p.sailing_id = t.sailing_id) then 'Q7|quarantined|0|unresolved promotion_instances reference'
                    when not exists (select 1 from {{ ref('stg_promotion_eligibility') }} e
            join {{ ref('stg_experiment_assignments') }} a on a.instance_id = e.instance_id
                and a.assignment_unit_id = e.assignment_unit_id
            where e.instance_id = t.instance_id and e.guest_id = t.guest_id and e.sailing_id = t.sailing_id) then 'Q7|quarantined|0|unresolved eligibility or assignment'
                    when exists (select 1 from {{ ref('stg_promotion_eligibility') }} e
            join {{ ref('stg_experiment_assignments') }} a on a.instance_id = e.instance_id
                and a.assignment_unit_id = e.assignment_unit_id
            join {{ ref('stg_promotion_instances') }} p on p.instance_id = e.instance_id
            where e.instance_id = t.instance_id and e.guest_id = t.guest_id and e.sailing_id = t.sailing_id
                and (t.event_at < a.assigned_at or t.event_at > p.evaluation_end_at)) then 'Q8|quarantined|0|exposure precedes assignment or follows evaluation'
                    when t.event_type is not null and t.event_type not in ('exposure', 'engagement') then 'Q7|quarantined|1|invalid event_type code'
                {% elif entity == 'promotion_redemptions' %}
                    when count(*) over (partition by t.redemption_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_promotion_instances') }} as p where p.instance_id = t.instance_id and p.sailing_id = t.sailing_id) then 'Q7|quarantined|0|unresolved promotion_instances reference'
                    when not exists (select 1 from {{ ref('stg_promotion_eligibility') }} as p where p.instance_id = t.instance_id and p.guest_id = t.guest_id and p.sailing_id = t.sailing_id) then 'Q7|quarantined|0|unresolved promotion_eligibility reference'
                    when not exists (select 1 from {{ ref('stg_transactions') }} as p where p.sale_line_id = t.sale_line_id and p.event_type = 'sale' and p.status = 'completed' and p.guest_id = t.guest_id and p.sailing_id = t.sailing_id) then 'Q7|quarantined|0|invalid or quarantined original redemption sale'
                    when exists (select 1 from {{ ref('stg_promotion_instances') }} p where p.instance_id = t.instance_id
            and (t.redeemed_at < p.window_start_at or t.redeemed_at >= p.window_end_at)) then 'Q8|quarantined|0|redemption outside offer window'
                {% elif entity == 'campaign_costs' %}
                    when count(*) over (partition by t.cost_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_campaigns') }} as p where p.campaign_id = t.campaign_id) then 'Q7|quarantined|0|unresolved campaigns reference'
                    when t.instance_id is not null and not exists (
            select 1 from {{ ref('stg_promotion_instances') }} i join {{ ref('stg_promotions') }} p
                on p.promotion_id = i.promotion_id
            where i.instance_id = t.instance_id and p.campaign_id = t.campaign_id) then 'Q7|quarantined|0|unresolved campaign cost instance'
                    when t.cost_amount < 0 then 'Q7|quarantined|1|invalid negative execution cost'
                    when t.currency is not null and t.currency not in ('USD') then 'Q7|quarantined|1|invalid currency code'
                {% elif entity == 'surveys' %}
                    when count(*) over (partition by t.response_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when t.recommendation_score not between 0 and 10 or t.overall_csat not between 1 and 5 then 'Q9|rejected|0|recommendation or CSAT outside permitted range'
                    when not exists (select 1 from {{ ref('stg_guest_sailings') }} as p where p.guest_id = t.guest_id and p.sailing_id = t.sailing_id and p.booking_status = 'sailed') then 'Q7|quarantined|0|unresolved surveyed guest-sailing'
                    when exists (select 1 from {{ ref('stg_sailings') }} p where p.sailing_id = t.sailing_id
            and t.received_at < p.debark_at) then 'Q8|quarantined|0|survey received before debarkation'
                {% elif entity == 'venue_ratings' %}
                    when count(*) over (partition by t.response_id, t.venue_id) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when t.csat not between 1 and 5 then 'Q9|rejected|0|venue CSAT outside permitted range'
                    when not exists (select 1 from {{ ref('stg_surveys') }} as p where p.response_id = t.response_id) then 'Q7|quarantined|0|unresolved or rejected survey response'
                    when (select count(*) from {{ ref('stg_surveys') }} r
            join {{ ref('stg_sailings') }} s on s.sailing_id = r.sailing_id
            join {{ ref('stg_venues') }} v on v.ship_id = s.ship_id and v.venue_id = t.venue_id
            where r.response_id = t.response_id and v.effective_from <= t.rated_service_date and (v.effective_to_exclusive is null or t.rated_service_date < v.effective_to_exclusive)) <> 1 then 'Q7|quarantined|0|unresolved rated ship venue at service date'
                    when not exists (select 1 from {{ ref('stg_surveys') }} r
            join {{ ref('stg_guest_sailings') }} g on g.guest_id = r.guest_id and g.sailing_id = r.sailing_id
            join {{ ref('stg_itinerary_days') }} d on d.sailing_id = r.sailing_id
                and d.operational_date = t.rated_service_date
            where r.response_id = t.response_id and t.rated_service_date >= g.eligible_from
                and (t.rated_service_date < g.eligible_to_exclusive
                    or (t.rated_service_date = g.eligible_to_exclusive and d.day_type = 'debark'))) then 'Q8|quarantined|0|venue rating outside rated sailing or eligibility'
                    when t.issue_severity is not null and t.issue_severity not in ('none', 'low', 'medium', 'high') then 'Q7|quarantined|1|invalid issue_severity code'
                {% elif entity == 'budget' %}
                    when count(*) over (partition by t.month, t.ship_id, t.revenue_center, t.budget_version) > 1 then 'Q7|quarantined|1|ambiguous business identity'
                    when not exists (select 1 from {{ ref('stg_ships') }} as p where p.ship_id = t.ship_id) then 'Q7|quarantined|0|unresolved ships reference'
                    when extract(day from t.month) <> 1 or t.issue_date > t.month then 'Q8|quarantined|1|invalid budget month or issue date'
                    when t.approved_amount < 0 then 'Q7|quarantined|1|invalid negative source budget'
                    when t.revenue_center is not null and t.revenue_center not in ('Bars', 'Specialty Dining', 'Spa', 'Retail', 'Shore Excursions', 'Casino', 'Photo', 'Internet', 'Beverage Packages') then 'Q7|quarantined|1|invalid revenue_center code'
                    when t.version_type is not null and t.version_type not in ('approved', 'revised_forecast') then 'Q7|quarantined|1|invalid version_type code'
                    when t.currency is not null and t.currency not in ('USD') then 'Q7|quarantined|1|invalid currency code'
                    when t.allocation_driver is not null and t.allocation_driver not in ('planned_pcd') then 'Q7|quarantined|1|invalid allocation_driver code'
                {% else %}
                    {{ exceptions.raise_compiler_error('Unknown staging entity: ' ~ entity) }}
                {% endif %}
                else null
            end as issue
        from typed as t
    )
    select a.*,
        nullif(split_part(issue, '|', 1), '') as reject_rule,
        nullif(split_part(issue, '|', 2), '') as reject_outcome,
        coalesce(split_part(issue, '|', 3) = '1', false) as publication_blocking,
        nullif(split_part(issue, '|', 4), '') as reject_reason,
        false as venue_recovered,
        false as money_normalized,
        {% if entity == 'sailings' %}
            case when capacity_recovered or split_part(issue, '|', 1) = 'Q10'
                then capacity_diagnostics else '{}'::jsonb end as diagnostics
        {% else %}
            '{}'::jsonb as diagnostics
        {% endif %}
    from assessed as a
{% endmacro %}
