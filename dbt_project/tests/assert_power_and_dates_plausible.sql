-- Power must be above 0 and below 1,000 kW, and the commissioning date
-- must not be after the register edition date. Returns rows that break a rule.
select
    charge_point_id,
    power_kw,
    commissioning_date
from {{ ref('stg_charge_points') }}
where
    power_kw is null
    or power_kw <= 0
    or power_kw >= 1000
    or commissioning_date > cast('{{ var("register_edition_date") }}' as date)
