{{ config(materialized='table') }}

-- Mean log wages by single-year cell and race, read by the wage regression
-- (D-83); each part keeps its own sample and weight from int_cps_wage_sample.

select
    income_year,
    sex,
    educ_group,
    educ_scheme,
    race3,
    pexp_year,
    sum(weekly_weight * ln(wage_real_wk)) filter (where in_weekly_sample)
    / sum(weekly_weight) filter (where in_weekly_sample)
        as ln_wage_real_wk_mean,
    count(*) filter (where in_weekly_sample) as n_obs_wk,
    sum(weekly_weight) filter (where in_weekly_sample) as weight_sum_wk,
    sum(hourly_weight * ln(wage_real_hr)) filter (where in_hourly_sample)
    / sum(hourly_weight) filter (where in_hourly_sample)
        as ln_wage_real_hr_mean,
    count(*) filter (where in_hourly_sample) as n_obs_hr,
    sum(hourly_weight) filter (where in_hourly_sample) as weight_sum_hr
from {{ ref('int_cps_wage_sample') }}
where in_weekly_sample or in_hourly_sample
group by income_year, sex, educ_group, educ_scheme, race3, pexp_year
