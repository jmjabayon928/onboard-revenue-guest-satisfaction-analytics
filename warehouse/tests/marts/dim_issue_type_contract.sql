with duplicate_grain as (
    select issue_type_key
    from {{ ref('dim_issue_type') }}
    group by issue_type_key
    having count(*) > 1
), invalid_keys as (
    select m.issue_type_key
    from {{ ref('dim_issue_type') }} as m
    
    where m.issue_type_key is null
        or m.issue_category is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
