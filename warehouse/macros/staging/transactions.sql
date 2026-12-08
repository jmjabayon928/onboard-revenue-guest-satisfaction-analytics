{# Q1/Q3/Q6/Q7/Q8. Do not perform financial recognition or apply the cutoff here. #}
{% macro transaction_stage_work() %}
    with typed as materialized ({{ typed_source('transactions') }}),
    duplicate_ids as (
        select event_id
        from {{ source('raw', 'transactions') }}
        group by event_id having count(*) > 1
    ),
    duplicates as (
        select r.event_id,
            count(distinct to_jsonb(r) - array['source_system', 'batch_id',
                'source_row_number', 'schema_version']) as variants,
            (array_agg(r.batch_id order by r.batch_id, r.source_row_number::integer))[1] as keep_batch,
            (array_agg(r.source_row_number::integer
                order by r.batch_id, r.source_row_number::integer))[1] as keep_ordinal
        from {{ source('raw', 'transactions') }} r
        join duplicate_ids d on d.event_id = r.event_id
        group by r.event_id
    ),
    batch_profile as (
        select r.batch_id,
            bool_and(r.money_unit = 'dollars') as all_dollars,
            bool_and(r.money_unit = 'cents') as all_cents,
            bool_and((r.unit_price is null or r.unit_price ~ '^-?[0-9]+$')
                and (r.discount_amount is null or r.discount_amount ~ '^-?[0-9]+$')
                and (r.tax_amount is null or r.tax_amount ~ '^-?[0-9]+$')
                and (r.unit_cost is null or r.unit_cost ~ '^-?[0-9]+$')
                and (r.other_variable_cost is null or r.other_variable_cost ~ '^-?[0-9]+$')
                and (r.booking_value is null or r.booking_value ~ '^-?[0-9]+$')
                and (r.refund_amount is null or r.refund_amount ~ '^-?[0-9]+$')
                and (r.net_adjustment is null or r.net_adjustment ~ '^-?[0-9]+$')
                and (r.cogs_delta is null or r.cogs_delta ~ '^-?[0-9]+$')) as integer_encoding,
            count(*) filter (where r.money_unit = 'cents') as cents_rows,
            count(*) filter (where r.event_type = 'sale' and r.unit_price::numeric > 0)
                as positive_sales,
            count(*) filter (where r.event_type = 'sale' and r.unit_price::numeric > 0
                and exists (
                    select 1 from {{ ref('stg_products') }} p
                    where p.product_id = r.product_id and p.unit_price > 0
                      and p.effective_from <= r.service_date::date
                      and (p.effective_to_exclusive is null
                           or r.service_date::date < p.effective_to_exclusive)
                      and r.unit_price::numeric >= 10 * p.unit_price * (case when p.commercial_model in ('commission', 'concession') then p.recognition_rate else 1 end)
                      and r.unit_price::numeric / 100 between
                          0.5 * p.unit_price * (case when p.commercial_model in ('commission', 'concession') then p.recognition_rate else 1 end)
                          and 2 * p.unit_price * (case when p.commercial_model in ('commission', 'concession') then p.recognition_rate else 1 end)
                )) as price_proofs,
            count(*) filter (where r.money_unit = 'cents' and r.event_type = 'sale'
                and r.unit_cost::numeric > 0 and exists (
                    select 1 from {{ ref('stg_products') }} p
                    where p.product_id = r.product_id and p.unit_cost > 0
                        and p.effective_from <= r.service_date::date
                        and (p.effective_to_exclusive is null
                             or r.service_date::date < p.effective_to_exclusive)
                        and r.unit_cost::numeric / 100 between 0.5 * p.unit_cost and 2 * p.unit_cost
                )) as cost_proofs
        from {{ source('raw', 'transactions') }} r
        group by r.batch_id
    ),
    mapped as materialized (
        select t.*, d.variants, d.keep_batch, d.keep_ordinal,
            b.all_dollars, b.all_cents, b.integer_encoding, b.price_proofs, b.cost_proofs, b.positive_sales, b.cents_rows,
            s.sailing_id as valid_sailing, g.guest_id as valid_guest_sailing,
            s.embark_date, s.debark_date, g.booking_date, g.booking_status,
            g.eligible_from, g.eligible_to_exclusive,
            day.operational_date as valid_service_day, day.day_type,
            day.local_utc_offset_minutes,
            pm.product_count, pm.product_venue, pm.product_center,
            vm.venue_count, vm.resolved_venue
        from typed t
        left join duplicates d on d.event_id = t.event_id
        join batch_profile b on b.batch_id = t.batch_id
        left join {{ ref('stg_sailings') }} s on s.sailing_id = t.sailing_id
        left join {{ ref('stg_guest_sailings') }} g
            on g.sailing_id = t.sailing_id and g.guest_id = t.guest_id
        left join {{ ref('stg_itinerary_days') }} day
            on day.sailing_id = t.sailing_id and day.operational_date = t.service_date
        left join lateral (
            select count(*) as product_count, min(p.venue_id) as product_venue,
                min(p.revenue_center) as product_center
            from {{ ref('stg_products') }} p
            where p.product_id = t.product_id and p.effective_from <= t.service_date and (p.effective_to_exclusive is null or t.service_date < p.effective_to_exclusive)
        ) pm on true
        left join lateral (
            select count(*) as venue_count, min(v.venue_id) as resolved_venue
            from {{ ref('stg_venues') }} v
            where v.venue_id = coalesce(t.venue_id, pm.product_venue)
                and v.ship_id = s.ship_id and v.revenue_center = pm.product_center
                and v.effective_from <= t.service_date and (v.effective_to_exclusive is null or t.service_date < v.effective_to_exclusive)
        ) vm on true
    ),
    scope_profile as (
        select batch_id,
            count(distinct (resolved_venue, date_trunc('month', service_date)))
                filter (where valid_service_day is not null and venue_count = 1
                    and product_count = 1) as venue_month_count
        from mapped
        group by batch_id
    ),
    assessed as materialized (
        select m.*, p.venue_month_count,
            case
                when variants > 1 then 'Q1|quarantined|1|conflicting event identity'
                when variants = 1 and (batch_id, source_row_number) <> (keep_batch, keep_ordinal)
                    then 'Q1|corrected|0|exact duplicate copy removed'
                when valid_sailing is null or valid_guest_sailing is null
                    then 'Q7|quarantined|0|unresolved sailing or guest-sailing'
                when valid_service_day is null
                    or (product_center = 'Shore Excursions' and day_type <> 'port')
                    or (booking_status = 'sailed' and (
                        service_date < eligible_from or service_date > eligible_to_exclusive
                        or (service_date = eligible_to_exclusive and day_type <> 'debark')))
                    then 'Q8|quarantined|0|invalid service date or itinerary role'
                when purchase_at > event_at
                    or service_status_at < purchase_at
                    or posting_date < (event_at at time zone 'UTC')::date
                    or (purchase_at is not null and (
                        (purchase_at at time zone 'UTC')::date < booking_date - 1
                        or ((purchase_at at time zone 'UTC')
                            + local_utc_offset_minutes * interval '1 minute')::date > service_date))
                    or (service_status = 'delivered' and
                        ((service_status_at at time zone 'UTC')
                         + local_utc_offset_minutes * interval '1 minute')::date < service_date)
                    then 'Q8|quarantined|0|invalid purchase, delivery or posting chronology'
                when product_count <> 1
                    then 'Q7|quarantined|0|unresolved or ambiguous effective product'
                when venue_id is null and (product_venue is null or venue_count <> 1)
                    then 'Q3|quarantined|0|missing venue without a unique effective mapping'
                when venue_count <> 1 or (venue_id is not null and product_venue is not null
                    and venue_id <> product_venue)
                    then 'Q7|quarantined|0|unresolved or inconsistent effective ship venue'
                when currency <> 'USD'
                    then 'Q6|quarantined|1|unsupported monetary currency'
                when all_dollars and positive_sales > 0 and price_proofs = positive_sales
                    then 'Q6|quarantined|1|catalogue-scale outlier without cents unit evidence'
                when not (all_dollars or (
                    all_cents and integer_encoding and price_proofs + cost_proofs > 0
                    and p.venue_month_count = 1))
                    then 'Q6|quarantined|1|unsubstantiated or mixed monetary batch encoding'
                else null
            end as initial_issue
        from mapped m join scope_profile p using (batch_id)
    ),
    ambiguous_sales as (
        select sale_line_id
        from assessed
        where event_type = 'sale' and sale_line_id is not null
        group by sale_line_id having count(distinct event_id) > 1
    ),
    valid_sales as (
        select a.sale_line_id, a.event_at, a.guest_id, a.sailing_id,
            a.product_id, a.resolved_venue, a.service_date
        from assessed a
        left join ambiguous_sales x on x.sale_line_id = a.sale_line_id
        where a.initial_issue is null and a.event_type = 'sale'
            and a.sale_line_id is not null and x.sale_line_id is null
    ),
    final_assessment as (
        select a.*,
            case
                when a.initial_issue is not null then a.initial_issue
                when x.sale_line_id is not null and a.event_type = 'sale'
                    then 'Q1|quarantined|1|conflicting original sale-line identity'
                when a.original_sale_line_id is not null and (
                    o.sale_line_id is null or (a.guest_id, a.sailing_id, a.product_id,
                        a.resolved_venue, a.service_date) is distinct from
                        (o.guest_id, o.sailing_id, o.product_id, o.resolved_venue, o.service_date))
                    then 'Q7|quarantined|0|linked original missing, quarantined or mismatched'
                when a.original_sale_line_id is not null and a.event_at < o.event_at
                    then 'Q8|quarantined|0|linked event precedes original sale'
                else null
            end as issue
        from assessed a
        left join ambiguous_sales x on x.sale_line_id = a.sale_line_id
        left join valid_sales o on o.sale_line_id = a.original_sale_line_id
    )
    select
        a.event_id,
        a.receipt_id,
        a.sale_line_id,
        a.original_sale_line_id,
        a.guest_id,
        a.sailing_id,
        a.product_id,
        coalesce(a.venue_id, a.resolved_venue) as venue_id,
        a.purchase_at,
        a.event_at,
        a.service_date,
        a.posting_date,
        a.quantity,
        (case when a.issue is not null then null
              when a.all_cents then a.unit_price / 100 else a.unit_price end)::numeric(18,2) as unit_price,
        (case when a.issue is not null then null
              when a.all_cents then a.discount_amount / 100 else a.discount_amount end)::numeric(18,2) as discount_amount,
        (case when a.issue is not null then null
              when a.all_cents then a.tax_amount / 100 else a.tax_amount end)::numeric(18,2) as tax_amount,
        (case when a.issue is not null then null
              when a.all_cents then a.unit_cost / 100 else a.unit_cost end)::numeric(18,2) as unit_cost,
        (case when a.issue is not null then null
              when a.all_cents then a.other_variable_cost / 100 else a.other_variable_cost end)::numeric(18,2) as other_variable_cost,
        (case when a.issue is not null then null
              when a.all_cents then a.booking_value / 100 else a.booking_value end)::numeric(18,2) as booking_value,
        a.currency,
        a.channel,
        a.status,
        a.event_type,
        a.service_status,
        case when a.issue is null then 'dollars' else a.money_unit end::text as money_unit,
        a.reason_code,
        a.source_system,
        a.batch_id,
        a.source_row_number,
        a.schema_version,
        (case when a.issue is not null then null
              when a.all_cents then a.refund_amount / 100 else a.refund_amount end)::numeric(18,2) as refund_amount,
        (case when a.issue is not null then null
              when a.all_cents then a.net_adjustment / 100 else a.net_adjustment end)::numeric(18,2) as net_adjustment,
        (case when a.issue is not null then null
              when a.all_cents then a.cogs_delta / 100 else a.cogs_delta end)::numeric(18,2) as cogs_delta,
        a.service_status_at,
        a.adjustment_authority_ref,
        nullif(split_part(a.issue, '|', 1), '') as reject_rule,
        nullif(split_part(a.issue, '|', 2), '') as reject_outcome,
        coalesce(split_part(a.issue, '|', 3) = '1', false) as publication_blocking,
        nullif(split_part(a.issue, '|', 4), '') as reject_reason,
        (a.issue is null and a.venue_id is null) as venue_recovered,
        (a.issue is null and a.all_cents) as money_normalized,
        case when a.issue is not null or a.venue_id is null or a.all_cents then
        jsonb_build_object('product_candidates', a.product_count,
            'venue_candidates', a.venue_count, 'original_unit', a.money_unit,
            'all_cents', a.all_cents, 'integer_encoding', a.integer_encoding,
            'price_proofs', a.price_proofs, 'cost_proofs', a.cost_proofs,
            'positive_sales', a.positive_sales, 'venue_month_count', a.venue_month_count,
            'canonical_batch', a.keep_batch, 'canonical_ordinal', a.keep_ordinal)
        else '{}'::jsonb end as diagnostics
    from final_assessment a
{% endmacro %}
