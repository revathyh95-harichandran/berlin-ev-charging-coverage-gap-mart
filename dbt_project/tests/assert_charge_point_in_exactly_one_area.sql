-- Every Berlin charging station must land in exactly one planning area.
-- Returns stations that match zero or several areas (should be none).
select
    charge_point_id,
    n_areas
from {{ ref('stg_charge_points') }}
where n_areas != 1
