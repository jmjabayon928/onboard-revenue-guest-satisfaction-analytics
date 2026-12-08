select month, ship_id, revenue_center, budget_version
from {{ ref('stg_budget') }}
group by month, ship_id, revenue_center, budget_version
having count(*) <> 1
union all
select min(month), min(ship_id), min(revenue_center), budget_version
from {{ ref('stg_budget') }}
group by budget_version
having count(distinct version_type) <> 1
