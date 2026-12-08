{{ config(materialized='table', schema='marts') }}

select {{ analytics_key(["party_type"]) }} as party_type_key, party_type
from (values ('solo'), ('couple'), ('family'), ('group')) as t(party_type)
