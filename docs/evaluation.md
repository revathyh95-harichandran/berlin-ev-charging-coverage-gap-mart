# Evaluation: does the gap score point to where chargers were built next?

All numbers below come from `scripts/evaluate_backtest.py` (raw output in
`docs/evaluation_numbers.json`). Nothing is rounded up or picked by hand.

## Set-up

- **Score at the cut-off.** I rebuilt the gap score with data up to **2022-12-31**:
  charging supply as of that day, residents as of 31.12.2022, traffic (2019) and
  OpenStreetMap places to stop (today's extract, the only edition used).
- **Target.** New public charge points commissioned from **2023-01-01** to the
  register edition date (2026-12-08), per 1,000 residents of the area.
- **Areas.** 537 of the 542 planning areas have at least 100 residents and get a score.
  491 of them (**91.4 %**) received at least one new charging station after the cut-off.
  In total 5,866 new charge points were commissioned in those areas.
- **Baseline.** Rank the areas by number of residents only.

## Results

| Ranking | Spearman vs new charge points per 1,000 residents | precision@50 (share of top 50 with ≥ 1 new station) | ROC AUC for "got a new station" |
|---|---|---|---|
| Gap score (rule) | **−0.25** (p < 0.001) | **0.94** | 0.58 |
| Residents only (baseline) | −0.07 (p = 0.11) | 0.96 | 0.75 |
| Base rate (random pick) | – | 0.914 | 0.50 |

- Charge points per 1,000 residents **at the cut-off** correlate **+0.22** (Spearman) with new
  charge points per 1,000 residents afterwards: areas that already had chargers got more.
- Gap score vs the raw count of new charge points (not per resident): Spearman −0.11.

### Stretch: logistic regression

A logistic regression on the same four inputs (z-scores of residents density, traffic density,
stops density and supply), 5-fold cross-validated, reaches **ROC AUC 0.67** for "got a new
station", against **0.58** for the rule and **0.75** for the residents-only baseline.
The largest coefficient is on places to stop (+0.51); supply at the cut-off has a **positive**
sign (+0.25), the opposite of what the gap logic assumes.

## What this means

The backtest does **not** support the gap score as a forecast of where operators build next.
The rank correlation is negative, and the top 50 gap areas got new chargers only slightly more
often than a random pick (94 % vs a 91.4 % base rate) and slightly less often than the
residents-only ranking (96 %). The most likely reason is that operators build where demand is
already proven: areas that already had chargers in 2022 received more of the new ones, which is
exactly the opposite of "fill the gap". The high base rate (nine in ten areas got something) also
makes precision@50 a weak test. So the score is useful as a planning view of *where supply is
thin compared with demand*, not as a prediction of market behaviour. A planner who wants to be
first in an under-served area can use it; a planner who wants to follow proven usage should
weight current utilisation (which is not in public data) much more.

## Known limits of this test

- The 2022 snapshot is rebuilt from today's register, so stations that closed before today are missing.
- OpenStreetMap places to stop are today's, not 2022's.
- Traffic volumes are from 2019 for both snapshots.
- New charge points are counted by commissioning date; the register has no usage data.
