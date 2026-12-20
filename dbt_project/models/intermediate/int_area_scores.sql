-- The gap score, per area and snapshot.
--   demand index = weighted average of the z-scores of the three demand drivers
--   supply index = z-score of charge points per 1,000 residents
--   gap score    = demand index - supply index  (high = much demand, little supply)
-- Each driver is log-transformed first (ln(1 + x)) so a handful of extreme
-- areas do not dominate. Areas with very few residents get no score.

with joined as (
    select
        d.snapshot,
        d.area_id,
        d.area_km2,
        d.residents,
        d.residents_per_km2,
        d.traffic_vehicle_km_per_km2,
        d.n_supermarkets,
        d.n_shopping,
        d.n_parking,
        d.stops_per_km2,
        s.n_stations,
        s.n_charge_points,
        s.total_kw,
        s.n_operators,
        s.hhi,
        s.coverage_share,
        d.residents >= {{ var('min_residents_for_score') }} as is_scored,
        case when d.residents > 0 then 1000.0 * s.n_charge_points / d.residents end as charge_points_per_1000,
        case when d.residents > 0 then 1000.0 * s.total_kw / d.residents end as kw_per_1000
    from {{ ref('int_area_demand') }} as d
    inner join {{ ref('int_area_supply') }} as s
        on d.snapshot = s.snapshot and d.area_id = s.area_id
),

-- Log-transformed inputs, only for scored areas (others stay null and are ignored).
logged as (
    select
        *,
        case when is_scored then ln(1 + residents_per_km2) end as log_residents_density,
        case when is_scored then ln(1 + traffic_vehicle_km_per_km2) end as log_traffic_density,
        case when is_scored then ln(1 + stops_per_km2) end as log_stops_density,
        case when is_scored then ln(1 + charge_points_per_1000) end as log_supply
    from joined
),

z as (
    select
        *,
        {{ zscore('log_residents_density') }} as z_residents_density,
        {{ zscore('log_traffic_density') }} as z_traffic_density,
        {{ zscore('log_stops_density') }} as z_stops_density,
        {{ zscore('log_supply') }} as z_supply
    from logged
),

{% set w_res = var('weight_residents_density') %}
{% set w_tra = var('weight_traffic_density') %}
{% set w_sto = var('weight_stops_density') %}

scored as (
    select
        *,
        (
            {{ w_res }} * z_residents_density
            + {{ w_tra }} * z_traffic_density
            + {{ w_sto }} * z_stops_density
        ) / ({{ w_res }} + {{ w_tra }} + {{ w_sto }}) as demand_index,
        z_supply as supply_index
    from z
)

select
    *,
    demand_index - supply_index as gap_score,
    case
        when is_scored
            then rank() over (partition by snapshot, is_scored order by demand_index - supply_index desc)
    end as gap_rank
from scored
