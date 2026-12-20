-- No planning area may have an empty or invalid shape.
select area_id
from {{ ref('stg_lor_areas') }}
where
    geom is null
    or st_isempty(geom)
    or area_km2 <= 0
