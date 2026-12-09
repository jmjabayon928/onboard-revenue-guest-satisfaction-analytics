with duplicate_grain as (
    select campaign_key
    from {{ ref('dim_campaign') }}
    group by campaign_key
    having count(*) > 1
), invalid_keys as (
    select m.campaign_key
    from {{ ref('dim_campaign') }} as m
    
    where m.campaign_key is null
        or m.campaign_id is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
