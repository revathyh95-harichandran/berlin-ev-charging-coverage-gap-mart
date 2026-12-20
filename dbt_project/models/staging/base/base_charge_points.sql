-- Cleans the raw register rows: German decimals to numbers, text dates to dates,
-- coordinates to a point in metres (EPSG:25833), and matches each station to
-- the planning area that contains it (point-in-polygon).

with source as (
    select * from {{ source('raw', 'charging_register') }}
),

cleaned as (
    select
        trim(station_id) as charge_point_id,
        trim(operator_raw) as operator_name,
        trim(status_raw) as status,
        trim(station_type_raw) as station_type,
        coalesce(try_cast(nullif(trim(n_charge_points_raw), '') as integer), 1) as n_charge_points,
        {{ german_to_double('power_kw_raw') }} as power_kw,
        coalesce(
            try_strptime(trim(commissioning_date_raw), '%d.%m.%Y'),
            try_strptime(trim(commissioning_date_raw), '%Y-%m-%d')
        )::date as commissioning_date,
        trim(city_raw) as city,
        trim(state_raw) as state,
        {{ german_to_double('latitude_raw') }} as latitude,
        {{ german_to_double('longitude_raw') }} as longitude
    from source
    -- A few station IDs appear twice in the register: keep the newest row per ID.
    qualify row_number() over (
        partition by trim(station_id)
        order by commissioning_date desc nulls last, n_charge_points desc
    ) = 1
),

with_point as (
    select
        *,
        case
            when latitude between 47 and 56 and longitude between 5 and 16
                then st_transform(st_point(longitude, latitude), 'EPSG:4326', 'EPSG:25833', always_xy := true)
        end as geom
    from cleaned
),

-- How many planning areas contain each point (should be exactly one inside Berlin).
area_match as (
    select
        p.charge_point_id,
        count(a.area_id) as n_areas,
        min(a.area_id) as area_id
    from with_point as p
    left join {{ ref('stg_lor_areas') }} as a
        on p.geom is not null and st_within(p.geom, a.geom)
    group by p.charge_point_id
)

select
    p.*,
    m.area_id,
    m.n_areas,
    -- "Says Berlin" = the register itself lists Berlin as state or city.
    (p.state = 'Berlin' or p.city like 'Berlin%') as says_berlin
from with_point as p
left join area_match as m
    on p.charge_point_id = m.charge_point_id
