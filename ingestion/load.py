"""Load the public source files from data/raw/ into the local DuckDB warehouse.

What it does, step by step:
1. Reads each source file (charging register CSV, planning areas, residents,
   traffic segments, OpenStreetMap places to stop).
2. Keeps only what the models need and turns every geometry into WKT text,
   so DuckDB's spatial extension can read it later.
3. Writes each table into the `raw` schema of data/warehouse.duckdb with dlt.

Every table is fully replaced on each run, so running the script twice gives
the same result (no duplicate rows).

Usage:
    python ingestion/load.py --run-date 2026-12-20
"""

import argparse
import csv
import logging
from datetime import date
from pathlib import Path

import dlt
import geopandas as gpd
import pandas as pd

# ---------------------------------------------------------------------------
# Paths and constants
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = REPO_ROOT / "data" / "raw"
WAREHOUSE = REPO_ROOT / "data" / "warehouse.duckdb"

REGISTER_FILE = "ladesaeulenregister_2026-12-08.csv"
LOR_FILE = "lor_2021_planungsraeume.geojson"
TRAFFIC_FILE = "verkehrsmengen_dtv_2019.geojson"
OSM_ZIP = "berlin-latest-free.shp.zip"
RESIDENT_FILES = {
    # file name -> label of the source edition
    "mss_2025_einwohner_planungsraum.geojson": "MSS 2025",
    "mss_2023_einwohner_planungsraum.geojson": "MSS 2023",
}

# A loose box around Berlin (WGS84). The exact match to planning areas
# happens later in dbt with a point-in-polygon join.
BERLIN_BOX = {"lat_min": 52.30, "lat_max": 52.70, "lon_min": 13.05, "lon_max": 13.80}

# Register columns we keep, with simple English names.
REGISTER_COLUMNS = {
    "Ladeeinrichtungs-ID": "station_id",
    "Betreiber": "operator_raw",
    "Status": "status_raw",
    "Art der Ladeeinrichtung": "station_type_raw",
    "Anzahl Ladepunkte": "n_charge_points_raw",
    "Nennleistung Ladeeinrichtung [kW]": "power_kw_raw",
    "Inbetriebnahmedatum": "commissioning_date_raw",
    "Straße": "street_raw",
    "Hausnummer": "house_number_raw",
    "Postleitzahl": "postcode_raw",
    "Ort": "city_raw",
    "Bundesland": "state_raw",
    "Breitengrad": "latitude_raw",
    "Längengrad": "longitude_raw",
}

# OpenStreetMap classes that count as "places to stop".
OSM_GROUPS = {
    "supermarket": {"layers": ["pois", "pois_a"], "classes": {"supermarket"}},
    "shopping": {"layers": ["pois", "pois_a"], "classes": {"mall", "department_store"}},
    "parking": {
        "layers": ["traffic", "traffic_a"],
        "classes": {"parking", "parking_multistorey", "parking_underground"},
    },
}

log = logging.getLogger("load")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def german_number(text):
    """Turn a German number like '52,5123' or '1.234,5' into a float (or None)."""
    if text is None:
        return None
    value = str(text).strip().replace(" ", "")
    if not value:
        return None
    if "," in value:
        value = value.replace(".", "").replace(",", ".")
    try:
        return float(value)
    except ValueError:
        return None


def find_header_row(lines, required=("Betreiber", "Breitengrad")):
    """The register has a few title lines above the table. Return the index
    of the first line that contains all required column names."""
    for index, line in enumerate(lines[:50]):
        if all(name in line for name in required):
            return index
    raise ValueError("Header row of the charging register not found")


# ---------------------------------------------------------------------------
# 1. Charging register (Bundesnetzagentur)
# ---------------------------------------------------------------------------
def read_charging_register(path):
    """Read the register as text, keep rows in or near Berlin, and keep the
    original German values (cleaning happens in dbt staging)."""
    # Look at the first lines only, to find where the real table starts.
    with open(path, encoding="utf-8-sig") as handle:
        first_lines = [handle.readline() for _ in range(50)]
    header_index = find_header_row(first_lines)

    # pandas handles quoted fields that contain line breaks (some addresses do).
    frame = pd.read_csv(path, sep=";", skiprows=header_index, dtype=str, keep_default_na=False,
                        encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL)
    frame.columns = [c.strip() for c in frame.columns]
    frame = frame[list(REGISTER_COLUMNS)].rename(columns=REGISTER_COLUMNS)

    # Keep rows that say Berlin OR whose coordinates fall in the Berlin box.
    lat = frame["latitude_raw"].map(german_number)
    lon = frame["longitude_raw"].map(german_number)
    in_box = lat.between(BERLIN_BOX["lat_min"], BERLIN_BOX["lat_max"]) & lon.between(
        BERLIN_BOX["lon_min"], BERLIN_BOX["lon_max"])
    says_berlin = frame["state_raw"].str.strip().eq("Berlin") | frame["city_raw"].str.strip().str.startswith("Berlin")
    berlin = frame[in_box | says_berlin].copy()
    log.info("Register: %s rows in Germany, %s kept for Berlin", len(frame), len(berlin))
    return berlin


# ---------------------------------------------------------------------------
# 2. Planning areas (LOR 2021, 542 Planungsräume)
# ---------------------------------------------------------------------------
def read_planning_areas(path):
    areas = gpd.read_file(path).to_crs(25833)
    areas = areas[["plr_id", "plr_name", "bzr_id", "bzr_name", "pgr_id", "pgr_name", "bez", "geometry"]]
    frame = pd.DataFrame(areas.drop(columns="geometry"))
    frame["geometry_wkt"] = areas.geometry.to_wkt()
    log.info("Planning areas: %s", len(frame))
    return frame


# ---------------------------------------------------------------------------
# 3. Residents per planning area (two reference dates)
# ---------------------------------------------------------------------------
def read_residents(raw_dir):
    parts = []
    for file_name, edition in RESIDENT_FILES.items():
        layer = gpd.read_file(raw_dir / file_name)
        frame = pd.DataFrame(layer[["plr_id", "ew", "zeit"]])
        frame["source_edition"] = edition
        parts.append(frame)
    residents = pd.concat(parts, ignore_index=True)
    log.info("Residents rows: %s", len(residents))
    return residents


# ---------------------------------------------------------------------------
# 4. Traffic volumes (Umweltatlas DTV 2019)
# ---------------------------------------------------------------------------
def read_traffic(path):
    segments = gpd.read_file(path).to_crs(25833)
    frame = pd.DataFrame(segments[["link_id", "elem_nr", "strklasse", "str_name", "dtvw_kfz"]])
    frame["geometry_wkt"] = segments.geometry.to_wkt()
    log.info("Traffic segments: %s", len(frame))
    return frame


# ---------------------------------------------------------------------------
# 5. OpenStreetMap places to stop (supermarkets, parking, shopping)
# ---------------------------------------------------------------------------
def read_osm_stops(zip_path):
    parts = []
    for group, spec in OSM_GROUPS.items():
        for layer in spec["layers"]:
            source = f"zip://{zip_path.as_posix()}!gis_osm_{layer}_free_1.shp"
            features = gpd.read_file(source, columns=["osm_id", "fclass"])
            features = features[features["fclass"].isin(spec["classes"])].to_crs(25833)
            # Areas (e.g. a car park polygon) become one point inside the shape.
            points = features.geometry.representative_point()
            frame = pd.DataFrame({
                "osm_id": features["osm_id"].astype(str),
                "fclass": features["fclass"],
                "stop_group": group,
                "source_layer": layer,
                "x_25833": points.x,
                "y_25833": points.y,
            })
            parts.append(frame)
    stops = pd.concat(parts, ignore_index=True).drop_duplicates(subset=["osm_id", "source_layer"])
    log.info("OSM places to stop: %s", len(stops))
    return stops


# ---------------------------------------------------------------------------
# Load everything with dlt
# ---------------------------------------------------------------------------
def run(run_date, raw_dir=RAW_DIR, warehouse=WAREHOUSE):
    tables = {
        "charging_register": read_charging_register(raw_dir / REGISTER_FILE),
        "lor_planning_areas": read_planning_areas(raw_dir / LOR_FILE),
        "residents": read_residents(raw_dir),
        "traffic_segments": read_traffic(raw_dir / TRAFFIC_FILE),
        "osm_stops": read_osm_stops(raw_dir / OSM_ZIP),
    }

    pipeline = dlt.pipeline(
        pipeline_name="berlin_ev_charging",
        destination=dlt.destinations.duckdb(str(warehouse)),
        dataset_name="raw",
    )

    # "replace" makes the load idempotent: a second run overwrites, never appends.
    for table_name, frame in tables.items():
        frame = frame.copy()
        frame["run_date"] = run_date.isoformat()
        # Plain Python rows (missing values as None) keep dlt free of extra dependencies.
        rows = frame.astype(object).where(frame.notna(), None).to_dict(orient="records")
        pipeline.run(rows, table_name=table_name, write_disposition="replace")
        log.info("Loaded raw.%s (%s rows)", table_name, len(frame))
    return {name: len(frame) for name, frame in tables.items()}


def main():
    parser = argparse.ArgumentParser(description="Load public source files into DuckDB")
    parser.add_argument("--run-date", type=date.fromisoformat, default=date.today(),
                        help="Date of this load, YYYY-MM-DD")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    counts = run(args.run_date)
    for name, count in counts.items():
        print(f"{name}: {count} rows")


if __name__ == "__main__":
    main()
