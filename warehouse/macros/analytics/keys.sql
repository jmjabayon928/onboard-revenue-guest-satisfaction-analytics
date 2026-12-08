{% macro analytics_key(expressions) -%}
md5(jsonb_build_array({% for expression in expressions %}{{ expression }}::text{% if not loop.last %}, {% endif %}{% endfor %})::text)
{%- endmacro %}

{% macro cutoff_date() -%}
cast('{{ var("cutoff") }}' as date)
{%- endmacro %}

{% macro utc_date(expression) -%}
({{ expression }} at time zone 'UTC')::date
{%- endmacro %}

{% macro money(expression) -%}
round(({{ expression }})::numeric, 2)::numeric(18,2)
{%- endmacro %}
