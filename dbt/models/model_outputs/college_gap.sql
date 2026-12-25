{{
    config(materialized='view', schema='model_outputs', tags=['model_outputs'])
}}

select
    run_name,
    income_year,
    gap,
    gap_raw,
    n_missing_cells
from {{ source('model_outputs', 'college_gap') }}
