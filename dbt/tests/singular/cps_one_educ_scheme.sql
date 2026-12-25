{{ config(severity='error') }}

-- D-79: educ_group codes of two crosswalks must not mix in a mart.

with schemes as (

    select
        educ_scheme,
        min(survey_year) as first_survey_year,
        max(survey_year) as last_survey_year
    from {{ ref('stg_cps_asec') }}
    group by educ_scheme

)

select *
from schemes
where (select count(*) from schemes) > 1
