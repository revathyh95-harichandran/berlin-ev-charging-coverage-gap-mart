# Berlin EV Charging Coverage Gap Mart

[![CI](https://github.com/revathyh95-harichandran/berlin-ev-charging-coverage-gap-mart/actions/workflows/ci.yml/badge.svg)](https://github.com/revathyh95-harichandran/berlin-ev-charging-coverage-gap-mart/actions/workflows/ci.yml) ![Python](https://img.shields.io/badge/Python-3.11-3776AB) ![DuckDB](https://img.shields.io/badge/DuckDB-spatial-FFF000) ![dbt](https://img.shields.io/badge/dbt-staging%20%E2%86%92%20marts%20%2B%20tests-FF694B) ![Power BI](https://img.shields.io/badge/Power%20BI-Shape%20Map-F2C811) ![Excel](https://img.shields.io/badge/Excel-VBA%20scenarios-217346)

**A charging planner needs to know which Berlin areas are short of public chargers. I scored all 542
planning areas: 28 have none. A backtest on 5,866 new charge points showed operators build where
chargers already are.**

| Power BI: where is Berlin short of public chargers? | Before → After: raw charging register vs. planning-area mart |
|---|---|
| ![Power BI dashboard](docs/screenshots/dashboard.png) | ![Before and after](docs/screenshots/before_after.png) |

| | Before (raw public files) | After (this mart) |
|---|---|---|
| Charging register | 120,230 stations in Germany, title lines, German decimals, line breaks in addresses | **5,208** Berlin stations, each matched to exactly **one** of 542 planning areas |
| Data problems | 2 duplicate station ids, 3 "Berlin" rows outside every area | Duplicates removed, outside rows counted in their own model |
| "Where are chargers missing?" | Not visible | **28** areas with no public charger; top-20 gap areas at **0.35** charge points per 1,000 residents (median 1.55) |
| "Does the score predict new sites?" | Untested | Backtest from 2022-12-31: ROC AUC **0.58** vs **0.75** for residents only. Areas with more chargers got more (Spearman +0.22) |
| "Would a site pay back?" | Not modelled | Excel 10-year cash flow per top-20 site, one macro runs Low / Base / High (illustrative inputs) |

**Stack:** Python (dlt, geopandas) · DuckDB spatial · dbt (staging → intermediate → marts, tests) ·
Power BI (Shape Map, TMDL) · Excel + VBA · pytest

**Problem:** a charging network planner needs to see which of Berlin's 542 planning areas have
the biggest gap between charging demand and public chargers, and whether a new site there
would pay back.

Built by **Revathy Harichandran** · [LinkedIn](https://www.linkedin.com/in/revathy-harichandran) · [GitHub](https://github.com/revathyh95-harichandran)

---

## KPIs

- Public charge points and total kW per 1,000 residents, per planning area (LOR Planungsraum)
- Coverage: share of each planning area within 300 m of a public charge point
- Demand drivers per area: residents per km², traffic on nearby roads, places to stop
  (supermarkets, parking, shopping) per km²
- Gap score per area and the top-20 candidate areas
- Competition: number of distinct operators per area and a concentration index (HHI)
- Backtest quality of the gap score (Spearman, precision@50, ROC AUC)
- Payback year and NPV per candidate site under Low / Base / High use (Excel)

## Architecture

Public files → dlt + geopandas → DuckDB with the spatial extension → dbt (staging → intermediate
→ marts, with tests) → CSV exports → Power BI page + Excel business case with a VBA macro.

## CRISP-DM

**1. Business understanding.** A planner wants a short list of areas where demand is high and
public charging is thin, plus a first check whether a fast charger there could pay back. The
answer has to be explainable in one sentence per area, so I used a simple weighted score, not a
black-box model.

**2. Data understanding.** Five public sources (see [data/SOURCES.md](data/SOURCES.md)). The
charging register has 120,230 stations in Germany, with title lines above the table, German
decimals and some line breaks inside address fields. 5,210 stations fall inside Berlin's 542
planning areas when placed by their coordinates. Every one of them has a commissioning date,
and none is in the future.

**3. Data preparation.** The loader finds the header row by its column names and loads all
sources into DuckDB. dbt cleans the types, converts German decimals and removes 2 duplicate
station ids. It moves everything to EPSG:25833 (metres) and matches each station to exactly one
planning area (point in polygon). 3 rows that say "Berlin" but have coordinates outside every
planning area are excluded and counted in a separate model. Coverage is the share of each
area inside the merged 300 m buffers around stations. Traffic is the length-weighted vehicle-km
per km² of the road segments inside each area. Places to stop are OSM points per km².

**4. Modelling.** Each demand driver is log-transformed and turned into a z-score. The demand
index is the mean of the three (equal weights, set in `dbt_project/dbt_project.yml`). The supply
index is the z-score of charge points per 1,000 residents. **Gap score = demand index − supply
index.** Areas with fewer than 100 residents (5 areas) get no score. The same models build a
second snapshot as of 2022-12-31 for the backtest.

**5. Evaluation.** I rebuilt the score with data up to 2022-12-31 and compared it with the
public charge points that were actually commissioned from 2023-01-01. The full write-up is in
[docs/evaluation.md](docs/evaluation.md), and the numbers are in the results below.

**6. Deployment.** The marts are exported to `bi/data/*.csv`. A one-page Power BI report reads
those files, so it opens on any PC. Its main visual is an interactive Shape Map of the 542
planning areas. It uses a TopoJSON file that `scripts/export_map.py` builds from the same
outlines, so it needs no online map service. Hover shows each area's details, and the district
slicer filters it. An Excel workbook turns the top-20 areas into a 10-year cash
flow per site, and a macro runs all three use scenarios in one click.

## Gap map

![Gap score by planning area, top-20 outlined](docs/screenshots/gap_map.png)

## Results

Today (register edition 2026-12-08):

- **8,010** public charge points at **5,208** stations; **2.06** charge points per 1,000 residents
- **28** planning areas have no public charge point; median coverage within 300 m is **78 %**
- The top-20 gap areas average **0.35** charge points per 1,000 residents (median of all areas:
  1.55). They sit mostly in Mitte (6), Friedrichshain-Kreuzberg, Lichtenberg and
  Marzahn-Hellersdorf (3 each).

Backtest (score as of 2022-12-31, 537 scored areas, 491 of them got a new station later):

| Ranking | Spearman vs new charge points per 1,000 residents | precision@50 | ROC AUC |
|---|---|---|---|
| Gap score | −0.25 | 0.94 | 0.58 |
| Residents only (baseline) | −0.07 | 0.96 | 0.75 |
| Base rate | – | 0.914 | 0.50 |

The score did **not** predict where chargers were built next. Areas that already had more
chargers in 2022 got more new ones afterwards (Spearman +0.22). Operators seem to build where
demand is already proven, not where the gap is. A cross-validated logistic regression on the
same inputs reached ROC AUC 0.67. So the score is a view of where supply is thin compared with
demand. It is not a forecast of what operators will do.

## Excel business case

`excel/charging_site_business_case.xlsm` takes the top-20 areas from `excel/top20_sites.csv`:

- **Inputs:** every assumption in one table (hardware and grid cost per 150 kW charger, sessions
  per day for Low / Base / High, kWh per session, margin per kWh, yearly opex, discount rate,
  10-year horizon). Each one is labelled "illustrative assumption", because none of them is
  market data.
- **Sites:** the 20 areas with their gap score. A use uplift factor comes from the score by
  formula, and it is capped.
- **CashFlow:** a 10-year cash flow per site with real formulas. It has NPV, cumulative cash, and
  the payback year via MATCH. The scenario cell is read with INDEX/CHOOSE.
- **Results:** filled by the macro.

The VBA module `scenario_runner` (source also in
[excel/scenario_runner.bas](excel/scenario_runner.bas)) has two subs:

- `RunAllScenarios` loops Low, Base and High. It sets the scenario cell, recalculates, copies
  each site's NPV and payback year into Results, puts the user's scenario back and writes a
  timestamp. The button on Results runs it.
- `RefreshSites` re-reads the exported CSV into the value columns of Sites. The formula columns
  stay intact.

With the illustrative inputs, no site pays back in 10 years under Low use. Under Base use they
pay back in year 9 or 10, and under High use in year 4 or 5.

## Limits

- Public chargers only. Private and company chargers are not in the register.
- No real usage data. The register has no sessions or kWh, so demand is a proxy.
- All numbers in the business case are illustrative assumptions, not market data.
- Traffic volumes are from 2019, for both snapshots.
- Residents come from the city's social monitoring (31.12.2024 and 31.12.2022), because the
  Amt's own files could not be downloaded on the day.
- The 2022 snapshot is rebuilt from today's register, so stations that closed before today are missing.
- OpenStreetMap places to stop are today's extract, also in the 2022 snapshot.

## How to run

```bash
pip install -r requirements.txt            # Python 3.11
python ingestion/load.py --run-date 2026-12-20
cd dbt_project && cp profiles.yml.example profiles.yml && dbt build --profiles-dir . && cd ..
python scripts/export_marts.py && python scripts/evaluate_backtest.py && pytest
```

Put the five source files into `data/raw/` first (see [data/SOURCES.md](data/SOURCES.md)).
Open `bi/berlin_ev_charging_gap.pbix` (or the `.pbip` project). The CSV folder stored in it is
an example path: set the `DataFolder` parameter to your own `bi\data\` folder (Transform data →
Edit parameters) and refresh. The map is Power BI's Shape
Map visual, which is still a preview feature: turn on Options → Preview features → "Shape map
visual" in Power BI Desktop once, then restart it.

## Repository layout

```
ingestion/load.py       read the public files and load them into DuckDB (dlt + geopandas)
dbt_project/            staging, intermediate and mart models, tests, score settings
scripts/                exports, backtest, figures, workbook and Power BI builders
tests/                  pytest for loading, the spatial join and the backtest
bi/                     Power BI report (.pbix and .pbip), its CSV data and the area map (maps/)
excel/                  business case workbook, VBA source, top-20 CSV
docs/                   evaluation and screenshots
data/SOURCES.md         sources, licences and credits (raw files stay local)
```

## Licence

The code in this repository is under the MIT licence (see `LICENSE`). The data keeps the licences
of its sources, listed below and in `data/SOURCES.md`.

## Data sources and credits

- Bundesnetzagentur, Ladesäulenregister, edition 2026-12-08, CC BY 4.0
- Amt für Statistik Berlin-Brandenburg, LOR 2021 planning areas, CC BY 3.0 DE
- Senatsverwaltung für Stadtentwicklung, Bauen und Wohnen Berlin, Monitoring Soziale
  Stadtentwicklung 2025 and 2023 (residents from the Einwohnerregister of the Amt für Statistik
  Berlin-Brandenburg), dl-de/zero-2.0
- Umweltatlas Berlin, Verkehrsmengen 2019, dl-de/zero-2.0
- © OpenStreetMap contributors, ODbL

---

- LinkedIn: https://www.linkedin.com/in/revathy-harichandran
- GitHub: https://github.com/revathyh95-harichandran
