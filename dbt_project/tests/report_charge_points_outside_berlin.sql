-- Report (warning only) the register rows that say Berlin but fall outside
-- every planning area. They are excluded from the models; the count is in the README.
{{ config(severity='warn') }}

select
    charge_point_id,
    exclusion_reason
from {{ ref('stg_charge_points_excluded') }}
