-- Places where a driver stops anyway: supermarkets, shopping centres, car parks.
-- One row per OpenStreetMap feature, as a point in metres (EPSG:25833).

with source as (
    select * from {{ source('raw', 'osm_stops') }}
)

select
    source_layer || ':' || osm_id as stop_id,
    stop_group,
    fclass as osm_class,
    st_point(x_25833, y_25833) as geom
from source
