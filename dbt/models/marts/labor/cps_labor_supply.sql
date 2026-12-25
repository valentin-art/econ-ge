{{ config(materialized='table') }}

-- Hours by single-year cell with the weekly and hourly mean wage beside them
-- (D-69); each part keeps its own sample and weight from int_cps_wage_sample.
-- 2080 hours make one full-time full-year worker (D-49).

select
    income_year,
    sex,
    educ_group,
    educ_scheme,
    pexp_year,
    sum(wgt_hrs) filter (where in_labor_sample) as hours_total,
    sum(wgt_hrs) filter (where in_labor_sample) / 2080 as ftfy_equivalent,
    count(*) filter (where in_labor_sample) as n_obs_hours,
    sum(weekly_weight * wage_real_wk) filter (where in_weekly_sample)
    / sum(weekly_weight) filter (where in_weekly_sample) as wage_real_wk_mean,
    sum(weekly_weight * ln(wage_real_wk)) filter (where in_weekly_sample)
    / sum(weekly_weight) filter (where in_weekly_sample)
        as ln_wage_real_wk_mean,
    count(*) filter (where in_weekly_sample) as n_obs_wk,
    sum(weekly_weight) filter (where in_weekly_sample) as weight_sum_wk,
    sum(hourly_weight * wage_real_hr) filter (where in_hourly_sample)
    / sum(hourly_weight) filter (where in_hourly_sample) as wage_real_hr_mean,
    sum(hourly_weight * ln(wage_real_hr)) filter (where in_hourly_sample)
    / sum(hourly_weight) filter (where in_hourly_sample)
        as ln_wage_real_hr_mean,
    count(*) filter (where in_hourly_sample) as n_obs_hr,
    sum(hourly_weight) filter (where in_hourly_sample) as weight_sum_hr
from {{ ref('int_cps_wage_sample') }}
group by income_year, sex, educ_group, educ_scheme, pexp_year
having count(*) filter (where in_labor_sample) > 0
