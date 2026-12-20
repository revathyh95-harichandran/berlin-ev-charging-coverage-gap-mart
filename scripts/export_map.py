"""Write the 542 planning-area outlines as a TopoJSON file for the Power BI Shape Map.

Power BI's Shape Map reads a custom map as TopoJSON. This script:
  1. reads the planning-area polygons from the warehouse (EPSG:25833, metres),
  2. simplifies the outlines a little (15 m tolerance) so the file stays small,
  3. converts them to longitude/latitude (EPSG:4326),
  4. turns outer rings clockwise, as the map engine expects,
  5. writes a plain TopoJSON file: one arc per polygon ring, keyed by area_id.

Usage:
    python scripts/export_map.py
"""

import json
from pathlib import Path

import duckdb
import geopandas as gpd
from shapely import wkb
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.polygon import orient

REPO_ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = REPO_ROOT / "data" / "warehouse.duckdb"
OUT_FILE = REPO_ROOT / "bi" / "maps" / "berlin_lor_2021.json"

SIMPLIFY_METRES = 15
DECIMALS = 5  # about 1 metre at Berlin's latitude


def read_areas():
    """Planning-area polygons with id and name, in EPSG:25833."""
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    frame = con.execute("""
        select area_id, area_name, geometry_wkb
        from main.stg_lor_areas
        order by area_id
    """).df()
    con.close()
    frame["geometry"] = frame["geometry_wkb"].map(lambda b: wkb.loads(bytes(b)))
    return gpd.GeoDataFrame(frame.drop(columns="geometry_wkb"), geometry="geometry", crs=25833)


def ring_to_arc(ring):
    """A polygon ring as a list of rounded [lon, lat] points."""
    return [[round(x, DECIMALS), round(y, DECIMALS)] for x, y in ring.coords]


def main():
    areas = read_areas()

    # Simplify in metres, then convert to longitude/latitude.
    areas["geometry"] = areas.geometry.simplify(SIMPLIFY_METRES, preserve_topology=True)
    areas = areas.to_crs(4326)

    # Build the TopoJSON pieces: every ring becomes one arc, and each
    # geometry lists the index numbers of its arcs.
    arcs = []
    geometries = []
    for row in areas.itertuples():
        polygons = row.geometry.geoms if isinstance(row.geometry, MultiPolygon) else [row.geometry]
        polygon_arcs = []
        for polygon in polygons:
            if not isinstance(polygon, Polygon):
                raise TypeError(f"unexpected geometry type: {type(polygon).__name__}")
            # The map engine expects outer rings clockwise (holes anti-clockwise);
            # otherwise it fills the whole globe except the area.
            polygon = orient(polygon, sign=-1.0)
            rings = []
            for ring in [polygon.exterior, *polygon.interiors]:
                arcs.append(ring_to_arc(ring))
                rings.append([len(arcs) - 1])
            polygon_arcs.append(rings)

        geometry = {
            "type": "MultiPolygon" if len(polygon_arcs) > 1 else "Polygon",
            "arcs": polygon_arcs if len(polygon_arcs) > 1 else polygon_arcs[0],
            "id": row.area_id,
            "properties": {"area_id": row.area_id, "area_name": row.area_name},
        }
        geometries.append(geometry)

    topology = {
        "type": "Topology",
        "objects": {"planning_areas": {"type": "GeometryCollection", "geometries": geometries}},
        "arcs": arcs,
    }

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(topology, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{OUT_FILE.relative_to(REPO_ROOT)}: {len(geometries)} areas, {OUT_FILE.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
