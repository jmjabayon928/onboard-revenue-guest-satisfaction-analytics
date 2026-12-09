with duplicate_grain as (
    select cabin_category_key
    from {{ ref('dim_cabin_category') }}
    group by cabin_category_key
    having count(*) > 1
), invalid_keys as (
    select m.cabin_category_key
    from {{ ref('dim_cabin_category') }} as m
    
    where m.cabin_category_key is null
        or m.cabin_category is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
