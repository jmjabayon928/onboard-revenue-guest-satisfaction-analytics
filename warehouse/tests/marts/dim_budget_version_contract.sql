with duplicate_grain as (
    select budget_version_key
    from {{ ref('dim_budget_version') }}
    group by budget_version_key
    having count(*) > 1
), invalid_keys as (
    select m.budget_version_key
    from {{ ref('dim_budget_version') }} as m
    
    where m.budget_version_key is null
        or m.budget_version is null
        or m.version_type is null
        or m.issue_date is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
