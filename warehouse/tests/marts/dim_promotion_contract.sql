with duplicate_grain as (
    select promotion_key
    from {{ ref('dim_promotion') }}
    group by promotion_key
    having count(*) > 1
), invalid_keys as (
    select m.promotion_key
    from {{ ref('dim_promotion') }} as m
    left join {{ ref('dim_campaign') }} as d0 on m.campaign_key = d0.campaign_key
    where m.promotion_key is null
        or m.promotion_id is null
        or m.campaign_key is null
        or (m.campaign_key is not null and d0.campaign_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
