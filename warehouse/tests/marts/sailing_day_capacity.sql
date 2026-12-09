select d.*
from {{ ref('fct_sailing_day') }} as d
join {{ ref('dim_ship') }} as h on d.ship_key = h.ship_key
where d.pcd < 0 or d.apcd < 0 or d.pcd > h.max_capacity
    or (d.day_type = 'debark' and (d.pcd <> 0 or d.apcd <> 0))
    or (d.apcd = 0 and d.pcd <> 0)
    or d.apcd not in (0, h.lower_berths)
