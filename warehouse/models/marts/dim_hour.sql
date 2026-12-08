{{ config(materialized='table', schema='marts') }}

select lpad(h::text, 2, '0') as hour_key, h as local_hour
from generate_series(0, 23) as t(h)
