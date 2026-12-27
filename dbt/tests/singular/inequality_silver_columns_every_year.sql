-- depends_on: {{ ref('stg_inequality') }}
{{ config(severity='error') }}

{{ silver_columns_every_year('inequality') }}

union all

-- read under inequality_low_wage = usd_40, by inequality only
select
    files.file_name,
    needed.column_name
from (select distinct file_name from schema_elements) as files
cross join (values ('wage_low_wk'), ('wage_low_hr')) as needed (column_name)
anti join schema_elements
    on
        files.file_name = schema_elements.file_name
        and needed.column_name = schema_elements.column_name
