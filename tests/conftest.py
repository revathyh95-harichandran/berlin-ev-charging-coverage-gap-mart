"""Shared test set-up: small synthetic source files (no real data is used in tests)."""

import sys
import zipfile
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import LineString, Point, box

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "ingestion"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

# A made-up 1 km x 1 km planning area in central Berlin (EPSG:25833 metres).
AREA = box(390000, 5818000, 391000, 5819000)

REGISTER_HEADER = (
    "Ladeeinrichtungs-ID;Betreiber;Anzeigename (Karte);Status;Art der Ladeeinrichtung;"
    "Anzahl Ladepunkte;Nennleistung Ladeeinrichtung [kW];Inbetriebnahmedatum;Straße;Hausnummer;"
    "Adresszusatz;Postleitzahl;Ort;Kreis/kreisfreie Stadt;Bundesland;Breitengrad;Längengrad"
)


def register_rows():
    """Three fake stations: two in Berlin (German decimals), one in Munich."""
    return [
        "1001;Test Operator A;;In Betrieb;Normalladeeinrichtung;2;22,0;15.03.2021;Teststraße;1;;10997;Berlin;Berlin;Berlin;52,5000;13,4100",
        "1002;Test Operator B;;In Betrieb;Schnellladeeinrichtung;1;150;01.06.2023;Prüfweg;5;;10243;Berlin;Berlin;Berlin;52,5100;13,4500",
        "1003;Test Operator A;;In Betrieb;Normalladeeinrichtung;2;11;01.01.2020;Musterstraße;9;;80331;München;München;Bayern;48,1371;11,5754",
    ]


@pytest.fixture
def raw_dir(tmp_path):
    """Write a full set of tiny synthetic source files in the same format as the real ones."""
    raw = tmp_path / "raw"
    raw.mkdir()

    # Charging register: title lines above the table, like the real file.
    lines = ["Ladesäulenregister (synthetic test file)", "Stand: test", "", REGISTER_HEADER] + register_rows()
    (raw / "ladesaeulenregister_2026-12-08.csv").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    # Planning areas.
    gpd.GeoDataFrame(
        {"plr_id": ["01100101"], "plr_name": ["Testplatz"], "bzr_id": ["011001"], "bzr_name": ["Testregion"],
         "pgr_id": ["0110"], "pgr_name": ["Testprognose"], "bez": ["01 - Mitte"]},
        geometry=[AREA], crs=25833,
    ).to_file(raw / "lor_2021_planungsraeume.geojson", driver="GeoJSON")

    # Residents (two editions).
    for year, zeit, ew in [(2025, 202412, 5000), (2023, 202212, 4800)]:
        gpd.GeoDataFrame({"plr_id": ["01100101"], "ew": [ew], "zeit": [zeit]},
                         geometry=[AREA.centroid], crs=25833).to_file(
            raw / f"mss_{year}_einwohner_planungsraum.geojson", driver="GeoJSON")

    # Traffic segments.
    gpd.GeoDataFrame(
        {"link_id": ["L1"], "elem_nr": ["E1"], "strklasse": ["II"], "str_name": ["Teststraße"], "dtvw_kfz": [12000]},
        geometry=[LineString([(389500, 5818500), (391500, 5818500)])], crs=25833,
    ).to_file(raw / "verkehrsmengen_dtv_2019.geojson", driver="GeoJSON")

    # OpenStreetMap layers as zipped shapefiles (WGS84, like the public OSM extract).
    shp_dir = tmp_path / "osm"
    shp_dir.mkdir()
    layers = {
        "pois": (["supermarket", "cafe"], [Point(13.41, 52.50), Point(13.42, 52.50)]),
        "pois_a": (["mall"], [Point(13.41, 52.505).buffer(0.0005)]),
        "traffic": (["parking"], [Point(13.415, 52.50)]),
        "traffic_a": (["parking_bicycle"], [Point(13.416, 52.50).buffer(0.0002)]),
    }
    with zipfile.ZipFile(raw / "berlin-latest-free.shp.zip", "w") as archive:
        for layer, (classes, geoms) in layers.items():
            name = f"gis_osm_{layer}_free_1"
            gpd.GeoDataFrame({"osm_id": [str(i) for i in range(len(classes))], "fclass": classes},
                             geometry=geoms, crs=4326).to_file(shp_dir / f"{name}.shp")
            for part in shp_dir.glob(f"{name}.*"):
                archive.write(part, part.name)
    return raw
