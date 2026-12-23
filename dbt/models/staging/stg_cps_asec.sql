{{ config(materialized='view') }}

-- One-to-one with silver.cps_asec. UPPERCASE source codes are quoted (D-36),
-- so sqlfluff CP02 needs no config; AGE_SRC / SEX_SRC are the raw codes.

select
    survey_year,
    income_year,
    sex,
    age,
    weight,
    wage_annual_nom,
    cpi_deflator,
    gdp_pce_deflator,
    _prov_core_demographics_sex_missing,
    _prov_age_topcode_hit,
    _prov_wage_topcode_hit,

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
