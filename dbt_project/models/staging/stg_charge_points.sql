-- Berlin charging stations: every register row whose coordinates fall inside
-- one of the 542 planning areas. One row = one charging station
-- (a station can have several charge points).

select
    charge_point_id,
    operator_name,
    status,
    station_type,
    n_charge_points,
    power_kw,
    commissioning_date,
    latitude,
    longitude,
    st_x(geom) as x_25833,
    st_y(geom) as y_25833,
    geom,
    area_id,
    n_areas
from {{ ref('base_charge_points') }}
where area_id is not null
