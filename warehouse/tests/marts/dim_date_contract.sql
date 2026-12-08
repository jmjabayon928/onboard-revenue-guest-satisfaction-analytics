with duplicate_grain as (
    select date_key
    from {{ ref('dim_date') }}
    group by date_key
    having count(*) > 1
), invalid_keys as (
    select m.date_key
    from {{ ref('dim_date') }} as m
    
    where m.date_key is null
        or m.operational_date is null
        or m.calendar_month is null
        or m.calendar_year is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
