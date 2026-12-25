{{ config(materialized='table') }}

-- Weighted hourly wage by cell (D-67); sample and weight come from
-- int_cps_wage_sample.

select
    income_year,
    sex,
    educ_group,
    educ_scheme,
    pexp_bin,
    sum(hourly_weight * wage_real_hr)
    / sum(hourly_weight) as wage_real_hr_mean,
    sum(hourly_weight * ln(wage_real_hr))
    / sum(hourly_weight) as ln_wage_real_hr_mean,
    count(*) as n_obs,
    sum(hourly_weight) as weight_sum
from {{ ref('int_cps_wage_sample') }}
where in_hourly_sample
group by income_year, sex, educ_group, educ_scheme, pexp_bin
