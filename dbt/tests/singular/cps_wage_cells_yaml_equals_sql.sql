-- The YAML copy against the SQL mart (D-100): a row per cell that differs or
-- is on one side only. Sums to 1e-9 relative, counts exact.
{{ config(severity='error') }}

with original as (

    select
        *,
        true as is_present
    from {{ ref('cps_wage_cells') }}

),

generated as (

    select
        *,
        true as is_present
    from {{ ref('cps_wage_cells_yaml') }}

)

select
    original.n_obs_wk as original_n_obs_wk,
    generated.n_obs_wk as generated_n_obs_wk,
    coalesce(original.income_year, generated.income_year) as income_year,
    coalesce(original.sex, generated.sex) as sex,
    coalesce(original.educ_group, generated.educ_group) as educ_group,
    coalesce(original.educ_scheme, generated.educ_scheme) as educ_scheme,
    coalesce(original.race3, generated.race3) as race3,
    coalesce(original.pexp_year, generated.pexp_year) as pexp_year
from original
full outer join generated
    on
        original.income_year is not distinct from generated.income_year
        and original.sex is not distinct from generated.sex
        and original.educ_group is not distinct from generated.educ_group
        and original.educ_scheme is not distinct from generated.educ_scheme
        and original.race3 is not distinct from generated.race3
        and original.pexp_year is not distinct from generated.pexp_year
where
    original.is_present is null
    or generated.is_present is null
    or original.n_obs_wk is distinct from generated.n_obs_wk
    or original.n_obs_hr is distinct from generated.n_obs_hr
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
