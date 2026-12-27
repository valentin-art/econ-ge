{{ config(materialized='view', schema='intermediate') }}

-- inequality_low_wage picks the low-wage columns (D-110). An unknown value
-- fails on read, as with the settings of the macro.
-- The ref stays in this file: a model run's manifest follows it (D-105).
with flagged as (

    select
        *,
        case cast(
            '{{ var("inequality_low_wage") }}' as enum ('usd_67', 'usd_40')
        )
            when 'usd_67' then wage_low_wk_km
            when 'usd_40' then wage_low_wk
        end as inequality_low_wk,
        case cast(
            '{{ var("inequality_low_wage") }}' as enum ('usd_67', 'usd_40')
        )
            when 'usd_67' then wage_low_hr_km
            when 'usd_40' then wage_low_hr
        end as inequality_low_hr
    from {{ ref('stg_inequality') }}

)

select * exclude (inequality_low_wk, inequality_low_hr)
from (
    {{ cps_wage_sample('flagged', 'inequality_low_wk', 'inequality_low_hr') }}
) as samples
