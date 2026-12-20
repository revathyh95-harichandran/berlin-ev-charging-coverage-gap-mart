-- Residents per planning area and reference date.
-- 'zeit' is year + month (e.g. 202412); the count is as of the last day of that month.

with source as (
    select * from {{ source('raw', 'residents') }}
)

select
    plr_id as area_id,
    cast(ew as integer) as residents,
    cast(last_day(strptime(cast(zeit as varchar) || '01', '%Y%m%d')) as date) as reference_date,
    source_edition
from source
