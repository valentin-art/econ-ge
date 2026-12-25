{{
    config(materialized='view', schema='model_outputs', tags=['model_outputs'])
}}

select
    run_name,
    regression,
    first_year,
    last_year,
    trend,
    term,
    estimate,
    std_error,
    published,
    n_obs,
    r_squared,
    estimate - published as difference
from {{ source('model_outputs', 'katz_murphy_estimates') }}
