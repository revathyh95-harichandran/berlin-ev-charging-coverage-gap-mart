-- Road segments with average weekday traffic (vehicles per day, 2019).

with source as (
    select * from {{ source('raw', 'traffic_segments') }}
)

select
    row_number() over (order by link_id, elem_nr) as segment_id,
    link_id,
    str_name as street_name,
    strklasse as road_class,
    cast(dtvw_kfz as double) as vehicles_per_day,
    st_geomfromtext(geometry_wkt) as geom,
    st_length(st_geomfromtext(geometry_wkt)) as length_m
from source
where dtvw_kfz is not null
