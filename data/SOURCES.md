# Data sources

All files were downloaded on **2026-12-20** into `data/raw/` (gitignored; nothing raw is committed).
`python ingestion/load.py` reads them from there.

| # | Dataset | Edition | URL | Licence | Credit line |
|---|---------|---------|-----|---------|-------------|
| 1 | Ladesäulenregister ("Liste der Ladesäulen"), Bundesnetzagentur | 2026-12-08 | https://data.bundesnetzagentur.de/Bundesnetzagentur/DE/Fachthemen/ElektrizitaetundGas/E-Mobilitaet/Ladesaeulenregister_BNetzA_2026-12-08.csv | CC BY 4.0 | Bundesnetzagentur, Ladesäulenregister (2026-12-08), CC BY 4.0 |
| 2 | LOR 2021 planning areas (542 Planungsräume), WFS `lor_2021`, layer `a_lor_plr_2021`, EPSG:25833 | LOR 2021 | https://gdi.berlin.de/services/wfs/lor_2021 | CC BY 3.0 DE | Amt für Statistik Berlin-Brandenburg, LOR 2021, CC BY 3.0 DE |
| 3a | Residents per planning area (column `ew`), Monitoring Soziale Stadtentwicklung 2025, WFS `mss_2025` | as of 31.12.2024 | https://gdi.berlin.de/services/wfs/mss_2025 | dl-de/zero-2.0 | Senatsverwaltung für Stadtentwicklung, Bauen und Wohnen Berlin, Monitoring Soziale Stadtentwicklung 2025; residents from the Einwohnerregister, Amt für Statistik Berlin-Brandenburg |
| 3b | Residents per planning area, Monitoring Soziale Stadtentwicklung 2023, WFS `mss_2023` | as of 31.12.2022 | https://gdi.berlin.de/services/wfs/mss_2023 | dl-de/zero-2.0 | as 3a, edition 2023 |
| 4 | Verkehrsmengen DTV 2019 (average daily traffic on road segments), Umweltatlas Berlin, WFS `verkehrsmengen_2019`, layer `dtvw2019kfz` | 2019 | https://gdi.berlin.de/services/wfs/verkehrsmengen_2019 | dl-de/zero-2.0 | Umweltatlas Berlin, Verkehrsmengen 2019 |
| 5 | OpenStreetMap Berlin extract (shapefile download) | berlin-latest, 2026-12-20 | https://download.geofabrik.de/europe/germany/berlin-latest-free.shp.zip | ODbL 1.0 | © OpenStreetMap contributors |

## Notes

- **Residents fallback.** The planned source was the Einwohnerregisterstatistik files of the
  Amt für Statistik Berlin-Brandenburg (Kleinraumdaten, `EWR_L21_*_Matrix.csv`). Their download
  links returned "not found" on 2026-12-20, so I used the resident counts published in the city's
  Monitoring Soziale Stadtentwicklung, which come from the same register. The newest edition is
  31.12.2024; the 31.12.2022 edition matches the backtest cut-off exactly.
- **Register.** The CSV has title lines above the table; the loader finds the header row by its
  column names. German decimal commas are converted in dbt. Operator names stay in the raw file
  and are never shown in outputs; only the operator count and HHI per area are published.
- **OSM tags used.** Supermarkets (`supermarket`), shopping (`mall`, `department_store`) and car
  parking (`parking`, `parking_multistorey`, `parking_underground`) from the POI, traffic and
  land-use layers.
