{{ config(materialized='table', schema='marts') }}

select {{ analytics_key(["cabin_category"]) }} as cabin_category_key, cabin_category
from (values ('interior'), ('oceanview'), ('balcony'), ('suite')) as t(cabin_category)
