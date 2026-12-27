{{ config(materialized='view') }}

-- One-to-one with silver.inequality_asec, `select *` as stg_cps_asec (D-99).

select
    *,
    current_timestamp as transformed_at
from {{ source('silver', 'inequality_asec') }}
