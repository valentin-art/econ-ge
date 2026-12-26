-- The YAML copy against the SQL mart (D-100): a row per cell that differs or
-- is on one side only. Sums and means to 1e-9 relative, counts exact;
-- ftfy_equivalent is not copied.
{{ config(severity='error') }}

select
    original.n_obs_hours as original_n_obs_hours,
    generated.n_obs_hours as generated_n_obs_hours,
    coalesce(original.income_year, generated.income_year) as income_year,
    coalesce(original.sex, generated.sex) as sex,
    coalesce(original.educ_group, generated.educ_group) as educ_group,
    coalesce(original.educ_scheme, generated.educ_scheme) as educ_scheme,
    coalesce(original.pexp_year, generated.pexp_year) as pexp_year
from {{ ref('cps_labor_supply') }} as original
full outer join {{ ref('cps_labor_supply_yaml') }} as generated
    on
        original.income_year is not distinct from generated.income_year
        and original.sex is not distinct from generated.sex
        and original.educ_group is not distinct from generated.educ_group
        and original.educ_scheme is not distinct from generated.educ_scheme
        and original.pexp_year is not distinct from generated.pexp_year
where
    original.n_obs_hours is distinct from generated.n_obs_hours
    or original.n_obs_wk is distinct from generated.n_obs_wk
    or original.n_obs_hr is distinct from generated.n_obs_hr
    or (original.hours_total is null) != (generated.hours_total is null)
    or abs(original.hours_total - generated.hours_total)
    > 1e-9 * abs(original.hours_total)
    or (original.wage_real_wk_mean is null)
    != (generated.wage_real_wk_mean is null)
    or abs(original.wage_real_wk_mean - generated.wage_real_wk_mean)
    > 1e-9 * abs(original.wage_real_wk_mean)
    or (original.wage_real_hr_mean is null)
    != (generated.wage_real_hr_mean is null)
    or abs(original.wage_real_hr_mean - generated.wage_real_hr_mean)
    > 1e-9 * abs(original.wage_real_hr_mean)
    or (original.ln_wage_real_wk_mean is null)
    != (generated.ln_wage_real_wk_mean is null)
    or abs(original.ln_wage_real_wk_mean - generated.ln_wage_real_wk_mean)
    > 1e-9 * abs(original.ln_wage_real_wk_mean)
    or (original.ln_wage_real_hr_mean is null)
    != (generated.ln_wage_real_hr_mean is null)
    or abs(original.ln_wage_real_hr_mean - generated.ln_wage_real_hr_mean)
    > 1e-9 * abs(original.ln_wage_real_hr_mean)
    or (original.weight_sum_wk is null) != (generated.weight_sum_wk is null)
    or abs(original.weight_sum_wk - generated.weight_sum_wk)
    > 1e-9 * abs(original.weight_sum_wk)
    or (original.weight_sum_hr is null) != (generated.weight_sum_hr is null)
    or abs(original.weight_sum_hr - generated.weight_sum_hr)
    > 1e-9 * abs(original.weight_sum_hr)
