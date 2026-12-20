"""Tests for ingestion/load.py on synthetic files."""

import duckdb
import pytest

import load


# German number text must become a plain float.
@pytest.mark.parametrize("text, expected", [
    ("22,0", 22.0), ("1.234,5", 1234.5), ("150", 150.0), ("52,5123", 52.5123), ("", None), (None, None),
])
def test_german_number(text, expected):
    assert load.german_number(text) == expected


def test_find_header_row_skips_title_lines():
    lines = ["Title", "", "Ladeeinrichtungs-ID;Betreiber;Breitengrad", "1;x;52,5"]
    assert load.find_header_row(lines) == 2


def test_register_keeps_only_berlin_rows(raw_dir):
    frame = load.read_charging_register(raw_dir / load.REGISTER_FILE)
    assert sorted(frame["station_id"]) == ["1001", "1002"]
    # Values stay as original German text; cleaning happens in dbt.
    assert frame.loc[frame["station_id"] == "1001", "power_kw_raw"].item() == "22,0"
    # Umlauts survive the round trip.
    assert "Prüfweg" in set(frame["street_raw"])


def test_osm_keeps_only_car_places_to_stop(raw_dir):
    stops = load.read_osm_stops(raw_dir / load.OSM_ZIP)
    assert sorted(stops["fclass"]) == ["mall", "parking", "supermarket"]
    # Points are in metres (EPSG:25833), roughly central Berlin.
    assert stops["x_25833"].between(370000, 416000).all()


def test_double_run_gives_no_duplicates(raw_dir, tmp_path):
    """Running the load twice must give the same row counts (idempotent)."""
    warehouse = tmp_path / "test.duckdb"
    first = load.run(load.date(2026, 12, 20), raw_dir=raw_dir, warehouse=warehouse)
    second = load.run(load.date(2026, 12, 20), raw_dir=raw_dir, warehouse=warehouse)
    assert first == second
    con = duckdb.connect(str(warehouse), read_only=True)
    for table, expected in second.items():
        count = con.execute(f"select count(*) from raw.{table}").fetchone()[0]
        assert count == expected, table
    con.close()
