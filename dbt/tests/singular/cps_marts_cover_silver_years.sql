{{ config(severity='warn') }}

-- A silver income year that a CPS mart has no row for: the samples lost it.
-- Known gaps: 1962 has no education in any mart, 1961 no labour supply (D-73).

with silver_years as (

    select distinct income_year
    from {{ ref('stg_cps_asec') }}

)

select
    'cps_wages_weekly' as mart,
    income_year
from silver_years
anti join {{ ref('cps_wages_weekly') }} using (income_year)
where income_year != 1962

union all

select
    'cps_wages_hourly' as mart,
    income_year
from silver_years
anti join {{ ref('cps_wages_hourly') }} using (income_year)
where income_year != 1962

union all

select
    'cps_labor_supply' as mart,
    income_year
from silver_years
anti join {{ ref('cps_labor_supply') }} using (income_year)
where income_year not in (1961, 1962)

union all

select
    'cps_wage_cells' as mart,
    income_year
from silver_years
anti join {{ ref('cps_wage_cells') }} using (income_year)
where income_year != 1962
