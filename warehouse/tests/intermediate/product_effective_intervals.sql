with periods as (
    select product_id, effective_from, effective_to,
        lead(effective_from) over (partition by product_id order by effective_from) as next_from
    from {{ ref('dim_product') }}
)
select * from periods
where (effective_to is not null and effective_to <= effective_from)
    or (next_from is not null and (effective_to is null or effective_to > next_from))
