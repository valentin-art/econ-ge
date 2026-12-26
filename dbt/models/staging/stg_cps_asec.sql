{{ config(materialized='view') }}

-- One-to-one with silver.cps_asec. `select *` (D-99): a column no model names
-- may be absent; source codes keep their UPPERCASE names.

select
    *,
    current_timestamp as transformed_at
from {{ source('silver', 'cps_asec') }}
