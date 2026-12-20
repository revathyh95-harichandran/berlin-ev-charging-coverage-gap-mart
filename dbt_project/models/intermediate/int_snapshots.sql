-- The two points in time the project looks at:
--   current  = the register edition date (what exists today)
--   backtest = the cut-off date (what a planner could have known then)

select
    'current' as snapshot,
    cast('{{ var("register_edition_date") }}' as date) as as_of_date,
    '{{ var("residents_edition_current") }}' as residents_edition

union all

select
    'backtest' as snapshot,
    cast('{{ var("backtest_cutoff_date") }}' as date) as as_of_date,
    '{{ var("residents_edition_backtest") }}' as residents_edition
