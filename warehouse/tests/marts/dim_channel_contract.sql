with duplicate_grain as (
    select channel_key
    from {{ ref('dim_channel') }}
    group by channel_key
    having count(*) > 1
), invalid_keys as (
    select m.channel_key
    from {{ ref('dim_channel') }} as m
    
    where m.channel_key is null
        or m.channel is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
