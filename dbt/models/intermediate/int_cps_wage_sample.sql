{{ config(materialized='view', schema='intermediate') }}

-- The ref stays in this file: a model run's manifest follows it (D-105).
{{ cps_wage_sample(ref('stg_cps_asec'), 'wage_low_wk_km', 'wage_low_hr_km') }}
