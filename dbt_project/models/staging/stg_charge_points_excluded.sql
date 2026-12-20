-- Register rows that say "Berlin" but do not land in any planning area
-- (bad or missing coordinates). They are excluded and counted in the README.

select
    charge_point_id,
    city,
    state,
    latitude,
    longitude,
    case
        when geom is null then 'missing or invalid coordinates'
        else 'coordinates outside the 542 planning areas'
    end as exclusion_reason
from {{ ref('base_charge_points') }}
where
    says_berlin
    and area_id is null
