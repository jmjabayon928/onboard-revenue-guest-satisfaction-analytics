{{ config(materialized='table', schema='marts') }}

select {{ analytics_key(["revenue_center"]) }} as revenue_center_key, revenue_center
from (values ('Bars'), ('Specialty Dining'), ('Spa'), ('Retail'), ('Shore Excursions'), ('Casino'), ('Photo'), ('Internet'), ('Beverage Packages')) as t(revenue_center)
