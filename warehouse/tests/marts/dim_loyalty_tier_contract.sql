with duplicate_grain as (
    select loyalty_tier_key
    from {{ ref('dim_loyalty_tier') }}
    group by loyalty_tier_key
    having count(*) > 1
), invalid_keys as (
    select m.loyalty_tier_key
    from {{ ref('dim_loyalty_tier') }} as m
    
    where m.loyalty_tier_key is null
        or m.loyalty_tier is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
