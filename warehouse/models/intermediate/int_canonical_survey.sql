{{ config(materialized='view', schema='intermediate') }}

select * from {{ ref('int_survey_selection') }} where is_canonical
