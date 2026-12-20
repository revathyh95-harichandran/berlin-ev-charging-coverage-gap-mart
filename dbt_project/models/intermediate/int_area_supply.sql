-- Charging supply per planning area and snapshot (one row per area per snapshot).
-- A station counts in a snapshot if it was commissioned on or before that date.
-- Note: the register lists stations that exist today, so the past snapshot
-- misses stations that have closed since then.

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

-- Every station that existed at each snapshot date.
stations as (
    select
        s.snapshot,
        c.charge_point_id,
        c.area_id,
        c.operator_name,
        c.n_charge_points,
        c.power_kw,
        c.geom
    from {{ ref('stg_charge_points') }} as c
    inner join snapshots as s
        on c.commissioning_date <= s.as_of_date
),

-- Counts, power and number of operators per area.
counts as (
    select
        snapshot,
        area_id,
        count(*) as n_stations,
        sum(n_charge_points) as n_charge_points,
        sum(power_kw) as total_kw,
        count(distinct operator_name) as n_operators
    from stations
    group by snapshot, area_id
),

-- Market concentration (HHI, 0-10,000) from each operator's share of charge points.
operator_points as (
    select
        snapshot,
        area_id,
        operator_name,
        sum(n_charge_points) as operator_points
    from stations
    group by snapshot, area_id, operator_name
),

operator_shares as (
    select
        snapshot,
        area_id,
        100.0 * operator_points / sum(operator_points) over (partition by snapshot, area_id) as share_pct
    from operator_points
),

hhi as (
    select
        snapshot,
        area_id,
        sum(share_pct * share_pct) as hhi
    from operator_shares
    group by snapshot, area_id
),

-- Coverage: merge 300 m circles around stations that reach the area, then
-- measure how much of the area they cover.
nearby_circles as (
    select
        st.snapshot,
        a.area_id,
        st_union_agg(st_buffer(st.geom, {{ var('coverage_radius_m') }})) as circles
    from stations as st
    inner join areas as a
        on st_dwithin(a.geom, st.geom, {{ var('coverage_radius_m') }})
    group by st.snapshot, a.area_id
),

coverage as (
    select
        n.snapshot,
        n.area_id,
        least(1.0, st_area(st_intersection(a.geom, n.circles)) / st_area(a.geom)) as coverage_share
    from nearby_circles as n
    inner join areas as a
        on n.area_id = a.area_id
),

-- One row for every area in every snapshot, zero where there is nothing.
grid as (
    select
        s.snapshot,
        a.area_id,
        a.area_km2
    from snapshots as s
    cross join areas as a
)

select
    g.snapshot,
    g.area_id,
    coalesce(c.n_stations, 0) as n_stations,
    coalesce(c.n_charge_points, 0) as n_charge_points,
    coalesce(c.total_kw, 0) as total_kw,
    coalesce(c.n_operators, 0) as n_operators,
    h.hhi,
    coalesce(cov.coverage_share, 0) as coverage_share
from grid as g
left join counts as c
    on g.snapshot = c.snapshot and g.area_id = c.area_id
left join hhi as h
    on g.snapshot = h.snapshot and g.area_id = h.area_id
left join coverage as cov
    on g.snapshot = cov.snapshot and g.area_id = cov.area_id
