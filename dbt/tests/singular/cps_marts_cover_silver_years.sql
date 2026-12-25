{{ config(severity='warn') }}

-- A silver income year that a CPS mart has no row for: the samples lost it.

with silver_years as (

    select distinct income_year
    from {{ ref('stg_cps_asec') }}

)

select
    'cps_wages_weekly' as mart,
    income_year
from silver_years
anti join {{ ref('cps_wages_weekly') }} using (income_year)

union all

select
    'cps_wages_hourly' as mart,
    income_year
from silver_years
anti join {{ ref('cps_wages_hourly') }} using (income_year)

union all

select
    'cps_labor_supply' as mart,
    income_year
from silver_years
anti join {{ ref('cps_labor_supply') }} using (income_year)
