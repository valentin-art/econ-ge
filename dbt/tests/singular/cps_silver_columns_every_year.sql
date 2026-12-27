-- depends_on: {{ ref('stg_cps_asec') }}
{{ config(severity='error') }}

{{ silver_columns_every_year('cps') }}
