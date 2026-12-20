-- One row per Berlin planning area (LOR 2021 Planungsraum).
-- Adds the district name, the area in km² and the centre point (all in metres, EPSG:25833).

with source as (
    select * from {{ source('raw', 'lor_planning_areas') }}
),

shaped as (
    select
        plr_id as area_id,
        plr_name as area_name,
        bzr_name as region_name,
        left(trim(bez), 2) as district_id,
        st_geomfromtext(geometry_wkt) as geom
    from source
)

select
    shaped.area_id,
    shaped.area_name,
    shaped.region_name,
    shaped.district_id,
    districts.district_name,
    st_area(shaped.geom) / 1e6 as area_km2,
    st_x(st_centroid(shaped.geom)) as centroid_x,
    st_y(st_centroid(shaped.geom)) as centroid_y,
    shaped.geom,
    st_aswkb(shaped.geom) as geometry_wkb
from shaped
left join {{ ref('districts') }} as districts
    on shaped.district_id = districts.district_id
