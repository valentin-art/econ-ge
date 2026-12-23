{{ config(materialized='view') }}

-- One-to-one with silver.cps_asec. Source codes are read unquoted and come
-- out lowercase (D-37); age_src / sex_src are the raw codes.

select
    survey_year,
    income_year,
    sex,
    age,
    weight,
    wage_annual_nom,
    wage_worker,
    self_employed,
    government_worker,
    educ4,
    race3,
    educ_years,
    pexp,
    usual_hours,
    weeks_worked,
    full_year,
    full_time,
    full_time_self,
    wgt_wks,
    wgt_hrs,
    wgt_hrs_ft,
    cpi_deflator,
    gdp_pce_deflator,
    _prov_core_demographics_sex_missing,
    _prov_education_bridge_missing,
    _prov_race_bridge_missing,
    _prov_schooling_years_missing,
    _prov_usual_hours_missing,
    _prov_usual_hours_out_of_bounds,
    _prov_weeks_worked_missing,
    _prov_weeks_worked_out_of_bounds,
    _prov_age_topcode_hit,
    _prov_wage_topcode_hit,
    _prov_wage_allocation_allocated,
    _prov_weeks_allocation_allocated,
    _prov_hours_allocation_allocated,

    incwage,
    age_src,
    sex_src,
    asecwt,
    popstat,
    classwly,
    wkswork1,
    wkswork2,
    uhrsworkly,
    educ,
    occly,
    qincwage,

    current_timestamp as transformed_at

from {{ source('silver', 'cps_asec') }}
