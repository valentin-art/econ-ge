{#
    Use the model's custom schema literally instead of dbt's default
    "<target_schema>_<custom_schema>" so a single dev target writes into the
    fixed staging/marts schemas. dbt creates them on demand; `silver` is not a
    real schema at all - it is parquet read in place (see models/sources.yml).
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
