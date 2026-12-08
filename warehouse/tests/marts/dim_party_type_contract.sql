with duplicate_grain as (
    select party_type_key
    from {{ ref('dim_party_type') }}
    group by party_type_key
    having count(*) > 1
), invalid_keys as (
    select m.party_type_key
    from {{ ref('dim_party_type') }} as m
    
    where m.party_type_key is null
        or m.party_type is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys
