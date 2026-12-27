-- Generated from config/gold/inequality.yaml by `uv run python -m src.jobs.build_gold_models`; do not edit by hand.
{{ config(materialized='table', schema='marts') }}

select
    src."income_year",
    src."sex",
    src."educ_group",
    src."educ_scheme",
    src."pexp_year",
    count(*) filter (where src."in_labor_sample" and src."wgt_hrs" != 0)
    as "n_obs_hours",
    sum(src."wgt_hrs") filter (where src."in_labor_sample" and src."wgt_hrs" != 0)
    as "hours_total",
    sum(src."weekly_weight" * src."wage_real_wk") filter (where src."in_weekly_sample" and src."weekly_weight" != 0 and src."wage_real_wk" is not null)
    / sum(src."weekly_weight") filter (where src."in_weekly_sample" and src."weekly_weight" != 0 and src."wage_real_wk" is not null)
    as "wage_real_wk_mean",
    sum(src."weekly_weight" * ln(case when src."in_weekly_sample" and src."weekly_weight" != 0 and src."wage_real_wk" is not null then src."wage_real_wk" end)) filter (where src."in_weekly_sample" and src."weekly_weight" != 0 and src."wage_real_wk" is not null)
    / sum(src."weekly_weight") filter (where src."in_weekly_sample" and src."weekly_weight" != 0 and src."wage_real_wk" is not null)
    as "ln_wage_real_wk_mean",
    count(*) filter (where src."in_weekly_sample" and src."weekly_weight" != 0 and src."wage_real_wk" is not null)
    as "n_obs_wk",
    sum(src."weekly_weight") filter (where src."in_weekly_sample" and src."weekly_weight" != 0 and src."wage_real_wk" is not null)
    as "weight_sum_wk",
    sum(src."hourly_weight" * src."wage_real_hr") filter (where src."in_hourly_sample" and src."hourly_weight" != 0 and src."wage_real_hr" is not null)
    / sum(src."hourly_weight") filter (where src."in_hourly_sample" and src."hourly_weight" != 0 and src."wage_real_hr" is not null)
    as "wage_real_hr_mean",
    sum(src."hourly_weight" * ln(case when src."in_hourly_sample" and src."hourly_weight" != 0 and src."wage_real_hr" is not null then src."wage_real_hr" end)) filter (where src."in_hourly_sample" and src."hourly_weight" != 0 and src."wage_real_hr" is not null)
    / sum(src."hourly_weight") filter (where src."in_hourly_sample" and src."hourly_weight" != 0 and src."wage_real_hr" is not null)
    as "ln_wage_real_hr_mean",
    count(*) filter (where src."in_hourly_sample" and src."hourly_weight" != 0 and src."wage_real_hr" is not null)
    as "n_obs_hr",
    sum(src."hourly_weight") filter (where src."in_hourly_sample" and src."hourly_weight" != 0 and src."wage_real_hr" is not null)
    as "weight_sum_hr"
from {{ ref('int_inequality_wage_sample') }} as src
where
    (src."in_labor_sample" and src."wgt_hrs" != 0)
    or (src."in_weekly_sample" and src."weekly_weight" != 0 and src."wage_real_wk" is not null)
    or (src."in_hourly_sample" and src."hourly_weight" != 0 and src."wage_real_hr" is not null)
group by
    src."income_year",
    src."sex",
    src."educ_group",
    src."educ_scheme",
    src."pexp_year"
having
    count(*) filter (where src."in_labor_sample" and src."wgt_hrs" != 0) > 0
