-- depends_on: {{ ref('stg_cps_asec') }}
{{ config(severity='error') }}

-- D-101: union_by_name reads a column absent from one year's file as null, and
-- that year would leave the marts silently. The list is STG_COLUMNS of tests/unit/dbt
-- without nilf, which no gold model reads (D-99).

with schema_elements as (

    select
        file_name,
        lower(name) as column_name
    from parquet_schema('{{ env_var('DATA_ROOT') }}/silver/cps/*.parquet')

),

needed (column_name) as (

    values
    ('survey_year'),
    ('income_year'),
    ('sex'),
    ('age'),
    ('weight'),
    ('educ_group'),
    ('educ_scheme'),
    ('race3'),
    ('pexp'),
    ('wage_real_wk'),
    ('wage_real_hr'),
    ('wage_low_wk_km'),
    ('wage_low_hr_km'),
    ('wage_worker'),
    ('self_employed'),
    ('classwly'),
    ('government_worker'),
    ('full_year'),
    ('full_time'),
    ('full_time_self'),
    ('wgt_wks'),
    ('wgt_hrs'),
    ('_prov_wage_allocation_allocated'),
    ('_prov_weeks_allocation_allocated'),
    ('_prov_hours_allocation_allocated')

)

select
    files.file_name,
    needed.column_name
from (select distinct file_name from schema_elements) as files
cross join needed
anti join schema_elements
    on
        files.file_name = schema_elements.file_name
        and lower(needed.column_name) = schema_elements.column_name
