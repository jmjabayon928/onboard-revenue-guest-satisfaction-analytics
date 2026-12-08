select * from {{ ref('fct_campaign_exposure') }}
where (engaged and not exposed) or (redeemed and not exposed)
    or (arm = 'control' and (exposed or engaged or redeemed))
    or eligibility_at > assigned_at or assigned_at >= window_start_at
