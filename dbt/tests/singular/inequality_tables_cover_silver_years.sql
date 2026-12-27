{{ config(severity='warn') }}

-- A silver income year that a table of inequality has no row for.
-- Known gaps as cps_marts_cover_silver_years: 1962, and 1961 for labour supply.

with silver_years as (

    select distinct income_year
    from {{ ref('stg_inequality') }}

)

select
    'inequality_wage_cells' as mart,
    income_year
from silver_years
anti join {{ ref('inequality_wage_cells') }} using (income_year)
where income_year != 1962

union all

select
    'inequality_labor_supply' as mart,
    income_year
from silver_years
anti join {{ ref('inequality_labor_supply') }} using (income_year)
where income_year not in (1961, 1962)
