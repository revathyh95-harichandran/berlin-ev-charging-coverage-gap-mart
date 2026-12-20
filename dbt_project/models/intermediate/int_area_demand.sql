-- Demand drivers per planning area and snapshot:
--   residents per km², traffic on roads inside the area (vehicle-km per day per km²),
--   places to stop (supermarkets, shopping centres, car parks) per km².
-- Traffic (2019) and OpenStreetMap (today) are the same in both snapshots.

with snapshots as (
    select * from {{ ref('int_snapshots') }}
),

areas as (
    select
        area_id,
        geom,
        area_km2
    from {{ ref('stg_lor_areas') }}
),

residents as (
    select
        s.snapshot,
        r.area_id,
        r.residents,
        r.reference_date
    from {{ ref('stg_residents') }} as r
    inner join snapshots as s
        on r.source_edition = s.residents_edition
),

-- Cut each road segment at the area border and weight traffic by the length inside.
traffic as (
    select
        a.area_id,
        sum(st_length(st_intersection(t.geom, a.geom)) / 1000.0 * t.vehicles_per_day) as vehicle_km_per_day
    from {{ ref('stg_traffic_segments') }} as t
    inner join areas as a
        on st_intersects(t.geom, a.geom)
    group by a.area_id
),

stops as (
    select
        a.area_id,
        count(*) filter (where o.stop_group = 'supermarket') as n_supermarkets,
        count(*) filter (where o.stop_group = 'shopping') as n_shopping,
        count(*) filter (where o.stop_group = 'parking') as n_parking,
        count(*) as n_stops
    from {{ ref('stg_osm_stops') }} as o
    inner join areas as a
        on st_within(o.geom, a.geom)
    group by a.area_id
)

select
    s.snapshot,
    a.area_id,
    a.area_km2,
    coalesce(r.residents, 0) as residents,
    r.reference_date as residents_reference_date,
    coalesce(r.residents, 0) / a.area_km2 as residents_per_km2,
    coalesce(t.vehicle_km_per_day, 0) as traffic_vehicle_km_per_day,
    coalesce(t.vehicle_km_per_day, 0) / a.area_km2 as traffic_vehicle_km_per_km2,
    coalesce(st.n_supermarkets, 0) as n_supermarkets,
    coalesce(st.n_shopping, 0) as n_shopping,
    coalesce(st.n_parking, 0) as n_parking,
    coalesce(st.n_stops, 0) as n_stops,
    coalesce(st.n_stops, 0) / a.area_km2 as stops_per_km2
from snapshots as s
cross join areas as a
left join residents as r
    on s.snapshot = r.snapshot and a.area_id = r.area_id
left join traffic as t
    on a.area_id = t.area_id
left join stops as st
    on a.area_id = st.area_id
