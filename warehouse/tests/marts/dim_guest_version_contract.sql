with duplicate_grain as (
    select guest_version_key
    from {{ ref('dim_guest_version') }}
    group by guest_version_key
    having count(*) > 1
), invalid_keys as (
    select m.guest_version_key
    from {{ ref('dim_guest_version') }} as m
    left join {{ ref('dim_guest') }} as d0 on m.guest_key = d0.guest_key
    left join {{ ref('dim_loyalty_tier') }} as d1 on m.loyalty_tier_key = d1.loyalty_tier_key
    where m.guest_version_key is null
        or m.guest_key is null
        or m.loyalty_tier is null
        or m.effective_from is null
        or m.is_current is null
        or m.loyalty_tier_key is null
        or (m.guest_key is not null and d0.guest_key is null)
        or (m.loyalty_tier_key is not null and d1.loyalty_tier_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
