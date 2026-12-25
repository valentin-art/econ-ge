{{ config(materialized='table') }}

-- Weighted weekly wage by cell (D-67); sample and weight come from
-- int_cps_wage_sample.

select
    income_year,
    sex,
    educ_group,
    educ_scheme,
    pexp_bin,
    sum(weekly_weight * wage_real_wk)
    / sum(weekly_weight) as wage_real_wk_mean,
    sum(weekly_weight * ln(wage_real_wk))
    / sum(weekly_weight) as ln_wage_real_wk_mean,
    count(*) as n_obs,
    sum(weekly_weight) as weight_sum
from {{ ref('int_cps_wage_sample') }}
-- the ten-year bins stop below 40 years (D-67, D-83)
where in_weekly_sample and pexp_bin is not null
group by income_year, sex, educ_group, educ_scheme, pexp_bin
