{{ config(materialized='view', schema='intermediate') }}

-- Sample flags and weights of the CPS marts (D-67 to D-69); no rows dropped.
-- An unknown setting fails on read by `case cast(.. as enum)`: DuckDB skips
-- an `else error()` or a bare cast on rows it never evaluates.

with rounded as (

    select
        *,
        case cast(
            '{{ var("cps_experience_rounding") }}' as enum ('nearest', 'floor')
        )
            -- halves up, as the authors' round() (D-88)
            when 'nearest' then floor(pexp + 0.5)
            when 'floor' then floor(pexp)
        end as pexp_whole
    from {{ ref('stg_cps_asec') }}

),

binned as (

    select
        * exclude (pexp_whole),
        case
            when pexp_whole between 0 and 48 then cast(pexp_whole as integer)
        end as pexp_year,
        case
            when pexp_year < 10 then 0
            when pexp_year < 20 then 10
            when pexp_year < 30 then 20
            when pexp_year < 40 then 30
        end as pexp_bin,
        full_year and case '{{ var("cps_full_time_flag") }}'
            when 'self' then full_time_self
            when 'hours_from_1976'
                then
                    case
                        when survey_year >= 1976 then full_time else
                            full_time_self
                    end
            when 'hours' then full_time
        end as is_ftfy
    from rounded

),

common as (

    select
        *,
        sex is not null
        and educ_group is not null
        and pexp_year is not null
        and weight > 0
        and age between {{ var("cps_age_min") }} and {{ var("cps_age_max") }}
        and wage_worker
        and case cast(
            '{{ var("cps_worker_class") }}' as enum (
                'private_and_government', 'private'
            )
        )
            when 'private_and_government' then true
            when 'private' then not government_worker
        end
        -- a null allocation flag keeps the row
        and case cast(
            '{{ var("cps_allocated") }}' as enum (
                'drop_earnings', 'drop_earnings_weeks_hours', 'keep'
            )
        )
            when
                'drop_earnings'
                then _prov_wage_allocation_allocated is not true
            when 'drop_earnings_weeks_hours'
                then
                    _prov_wage_allocation_allocated is not true
                    and _prov_weeks_allocation_allocated is not true
                    and _prov_hours_allocation_allocated is not true
            when 'keep' then true
        end
        -- checked here because no FTFY branch may be taken at all
        and case cast(
            '{{ var("cps_full_time_flag") }}' as enum (
                'self', 'hours_from_1976', 'hours'
            )
        )
            when 'self' then true
            when 'hours_from_1976' then true
            when 'hours' then true
        end
            as in_common
    from binned

)

select
    * exclude (is_ftfy, in_common),

    coalesce(
        in_common
        and wage_real_wk is not null
        and not wage_low_wk_km
        and case cast(
            '{{ var("cps_weekly_sample") }}' as enum ('ftfy', 'all_workers')
        )
            when 'ftfy' then is_ftfy
            when 'all_workers' then true
        end,
        false
    ) as in_weekly_sample,

    coalesce(
        in_common
        and wage_real_hr is not null
        and not wage_low_hr_km
        and case cast(
            '{{ var("cps_hourly_sample") }}' as enum ('all_workers', 'ftfy')
        )
            when 'all_workers' then true
            when 'ftfy' then is_ftfy
        end,
        false
    ) as in_hourly_sample,

    -- hours, not prices: no wage, low-wage or allocation condition (D-69);
    -- 29 is CLASSWLY's unpaid family worker, False in both flags like a
    -- non-worker (D-39)
    coalesce(
        -- D-73: the 1962 survey lacks income for a quarter of the weighted
        -- sample, so 1961 hours are about 30% too low
        income_year >= 1963
        and sex is not null
        and educ_group is not null
        and pexp_year is not null
        and wgt_hrs > 0
        and age between {{ var("cps_age_min") }} and {{ var("cps_age_max") }}
        and case cast(
            '{{ var("cps_labor_sample") }}' as enum (
                'wage_and_self_employed', 'all_workers'
            )
        )
            when 'wage_and_self_employed' then wage_worker or self_employed
            when
                'all_workers'
                then wage_worker or self_employed or classwly = 29
        end,
        false
    ) as in_labor_sample,

    case cast('{{ var("cps_weights") }}' as enum ('akk', 'person'))
        when 'akk' then wgt_wks
        when 'person' then weight
    end as weekly_weight,

    case cast('{{ var("cps_weights") }}' as enum ('akk', 'person'))
        when 'akk' then wgt_hrs
        when 'person' then weight
    end as hourly_weight

from common
