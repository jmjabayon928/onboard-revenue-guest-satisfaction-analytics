with duplicate_grain as (
    select event_id
    from {{ ref('fct_transaction_line') }}
    group by event_id
    having count(*) > 1
), invalid_keys as (
    select m.event_id
    from {{ ref('fct_transaction_line') }} as m
    left join {{ ref('dim_guest') }} as d0 on m.guest_key = d0.guest_key
    left join {{ ref('dim_sailing') }} as d1 on m.sailing_key = d1.sailing_key
    left join {{ ref('dim_product') }} as d2 on m.product_key = d2.product_key
    left join {{ ref('dim_venue') }} as d3 on m.venue_key = d3.venue_key
    left join {{ ref('dim_revenue_center') }} as d4 on m.revenue_center_key = d4.revenue_center_key
    left join {{ ref('dim_date') }} as d5 on m.purchase_date_key = d5.date_key
    left join {{ ref('dim_date') }} as d6 on m.service_date_key = d6.date_key
    left join {{ ref('dim_date') }} as d7 on m.posting_date_key = d7.date_key
    left join {{ ref('dim_hour') }} as d8 on m.hour_key = d8.hour_key
    left join {{ ref('dim_guest_version') }} as d9 on m.transaction_guest_version_key = d9.guest_version_key
    left join {{ ref('dim_guest_version') }} as d10 on m.embark_guest_version_key = d10.guest_version_key
    left join {{ ref('dim_channel') }} as d11 on m.channel_key = d11.channel_key
    left join {{ ref('dim_ship') }} as d12 on m.ship_key = d12.ship_key
    left join {{ ref('dim_cabin_category') }} as d13 on m.cabin_category_key = d13.cabin_category_key
    left join {{ ref('dim_party_type') }} as d14 on m.party_type_key = d14.party_type_key
    left join {{ ref('dim_channel') }} as d15 on m.booking_channel_key = d15.channel_key
    left join {{ ref('dim_loyalty_tier') }} as d16 on m.embark_loyalty_tier_key = d16.loyalty_tier_key
    where m.event_id is null
        or m.guest_key is null
        or m.sailing_key is null
        or m.product_key is null
        or m.venue_key is null
        or m.revenue_center_key is null
        or m.service_date_key is null
        or m.posting_date_key is null
        or m.event_at is null
        or m.transaction_guest_version_key is null
        or m.embark_guest_version_key is null
        or m.channel_key is null
        or m.event_type is null
        or m.gross_sales is null
        or m.discount_amount is null
        or m.refund_amount is null
        or m.net_adjustment is null
        or m.net_revenue is null
        or m.tax_collected is null
        or m.recognized_cogs is null
        or m.other_variable_cost is null
        or m.completed_sale_receipt is null
        or m.ship_key is null
        or m.commercial_model is null
        or m.service_status is null
        or m.cabin_category_key is null
        or m.party_type_key is null
        or m.booking_channel_key is null
        or m.positive_completed_purchase is null
        or m.embark_loyalty_tier_key is null
        or (m.guest_key is not null and d0.guest_key is null)
        or (m.sailing_key is not null and d1.sailing_key is null)
        or (m.product_key is not null and d2.product_key is null)
        or (m.venue_key is not null and d3.venue_key is null)
        or (m.revenue_center_key is not null and d4.revenue_center_key is null)
        or (m.purchase_date_key is not null and d5.date_key is null)
        or (m.service_date_key is not null and d6.date_key is null)
        or (m.posting_date_key is not null and d7.date_key is null)
        or (m.hour_key is not null and d8.hour_key is null)
        or (m.transaction_guest_version_key is not null and d9.guest_version_key is null)
        or (m.embark_guest_version_key is not null and d10.guest_version_key is null)
        or (m.channel_key is not null and d11.channel_key is null)
        or (m.ship_key is not null and d12.ship_key is null)
        or (m.cabin_category_key is not null and d13.cabin_category_key is null)
        or (m.party_type_key is not null and d14.party_type_key is null)
        or (m.booking_channel_key is not null and d15.channel_key is null)
        or (m.embark_loyalty_tier_key is not null and d16.loyalty_tier_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
