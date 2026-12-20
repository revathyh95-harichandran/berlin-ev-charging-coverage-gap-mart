-- Backtest: would the score have pointed to where chargers were built next?
-- The score uses only data up to the cut-off date (supply as of 2022-12-31,
-- residents as of 2022-12-31). The target is what happened afterwards:
-- charge points commissioned from the day after the cut-off until the register date.
-- Baseline: rank areas by residents only.

with scores as (
    select * from {{ ref('int_area_scores') }}
    where snapshot = 'backtest'
),

new_points as (
    select
        area_id,
        count(*) as new_stations,
        sum(n_charge_points) as new_charge_points
    from {{ ref('stg_charge_points') }}
    where
        commissioning_date > cast('{{ var("backtest_cutoff_date") }}' as date)
        and commissioning_date <= cast('{{ var("register_edition_date") }}' as date)
    group by area_id
)

select
    s.area_id,
    a.district_name,
    s.residents as residents_at_cutoff,
    s.n_charge_points as charge_points_at_cutoff,
    round(s.charge_points_per_1000, 3) as charge_points_per_1000_at_cutoff,
    s.is_scored,
    round(s.gap_score, 4) as gap_score_at_cutoff,
    s.gap_rank as gap_rank_at_cutoff,
    case
        when s.is_scored then rank() over (partition by s.is_scored order by s.residents desc)
    end as baseline_rank_residents,
    coalesce(n.new_stations, 0) as new_stations,
    coalesce(n.new_charge_points, 0) as new_charge_points,
    case
        when s.residents > 0 then round(1000.0 * coalesce(n.new_charge_points, 0) / s.residents, 3)
    end as new_charge_points_per_1000,
    coalesce(n.new_stations, 0) > 0 as got_new_charge_point
from scores as s
inner join {{ ref('stg_lor_areas') }} as a
    on s.area_id = a.area_id
left join new_points as n
    on s.area_id = n.area_id
