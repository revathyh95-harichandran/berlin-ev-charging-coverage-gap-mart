-- One row per Berlin planning area: today's demand, supply, gap score and rank.
-- The top-N areas (default 20) are the candidate areas for new charging sites.

select
    a.area_id,
    a.area_name,
    a.region_name,
    a.district_id,
    a.district_name,
    round(a.area_km2, 3) as area_km2,
    round(a.centroid_x, 1) as centroid_x,
    round(a.centroid_y, 1) as centroid_y,
    s.residents,
    round(s.residents_per_km2, 1) as residents_per_km2,
    round(s.traffic_vehicle_km_per_km2, 1) as traffic_vehicle_km_per_km2,
    s.n_supermarkets,
    s.n_shopping,
    s.n_parking,
    round(s.stops_per_km2, 2) as stops_per_km2,
    s.n_stations,
    s.n_charge_points,
    round(s.total_kw, 1) as total_kw,
    round(s.charge_points_per_1000, 3) as charge_points_per_1000,
    round(s.kw_per_1000, 2) as kw_per_1000,
    s.n_operators,
    round(s.hhi, 0) as hhi,
    round(s.coverage_share, 4) as coverage_share,
    s.is_scored,
    round(s.demand_index, 4) as demand_index,
    round(s.supply_index, 4) as supply_index,
    round(s.gap_score, 4) as gap_score,
    s.gap_rank,
    coalesce(s.gap_rank <= {{ var('top_n_candidates') }}, false) as is_top20
from {{ ref('int_area_scores') }} as s
inner join {{ ref('stg_lor_areas') }} as a
    on s.area_id = a.area_id
where s.snapshot = 'current'
