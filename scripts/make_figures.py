"""Draw the static figures for the README.

  docs/screenshots/gap_map.png       choropleth of the gap score, top-20 areas outlined
  docs/screenshots/before_after.png  10 raw register rows next to their planning-area rows

Operator names are never drawn.

Usage:
    python scripts/make_figures.py
"""

from pathlib import Path

import duckdb
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from shapely import wkb  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = REPO_ROOT / "data" / "warehouse.duckdb"
OUT_DIR = REPO_ROOT / "docs" / "screenshots"

# Colours: one blue ramp for magnitude, one orange accent for "top-20 gap" only.
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#519ced", "#2370cd", "#0f4a96"]
ACCENT = "#f47230"
NEUTRAL = "#e7e7e7"
INK = "#191919"
INK_2 = "#666666"
CREDITS = ("Sources: Bundesnetzagentur Ladesäulenregister (CC BY 4.0); Amt für Statistik Berlin-Brandenburg, "
           "LOR 2021 (CC BY 3.0 DE); SenStadt Monitoring Soziale Stadtentwicklung (dl-de/zero-2.0); "
           "Umweltatlas Berlin DTV 2019 (dl-de/zero-2.0); © OpenStreetMap contributors (ODbL).")


def connect():
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    con.execute("load spatial")
    return con


def draw_gap_map(con):
    """Choropleth in five equal-count classes of the gap score."""
    frame = con.execute("""
        select m.area_id, m.gap_score, m.is_scored, m.is_top20, m.gap_rank, a.geometry_wkb
        from main.mart_area_gap_score m
        join main.stg_lor_areas a using (area_id)
    """).df()
    frame["geometry"] = frame["geometry_wkb"].map(lambda b: wkb.loads(bytes(b)))
    areas = gpd.GeoDataFrame(frame.drop(columns="geometry_wkb"), geometry="geometry", crs=25833)

    scored = areas[areas["is_scored"]]
    bins = scored["gap_score"].quantile([0, 0.2, 0.4, 0.6, 0.8, 1.0]).to_list()
    cmap = ListedColormap(BLUE_RAMP)
    norm = BoundaryNorm(bins, cmap.N)

    fig, ax = plt.subplots(figsize=(11, 9), dpi=150)
    areas[~areas["is_scored"]].plot(ax=ax, color=NEUTRAL, edgecolor="white", linewidth=0.3)
    scored.plot(ax=ax, column="gap_score", cmap=cmap, norm=norm, edgecolor="white", linewidth=0.3)
    areas[areas["is_top20"]].boundary.plot(ax=ax, color=ACCENT, linewidth=1.8)

    ax.set_axis_off()
    ax.set_title("Where is Berlin short of public chargers compared with demand?",
                 loc="left", fontsize=15, color=INK, pad=12)
    ax.text(0, 1.0, "Gap score per planning area (542 LOR areas): demand index minus supply index. "
                    "Darker = bigger gap.", transform=ax.transAxes, fontsize=9.5, color=INK_2, va="bottom")

    labels = [f"{bins[i]:.2f} to {bins[i + 1]:.2f}" for i in range(5)]
    handles = [Patch(facecolor=c, edgecolor="none", label=label) for c, label in zip(BLUE_RAMP, labels)]
    handles.append(Patch(facecolor="white", edgecolor=ACCENT, linewidth=1.8, label="Top-20 gap area"))
    handles.append(Patch(facecolor=NEUTRAL, edgecolor="none", label="Fewer than 100 residents (no score)"))
    ax.legend(handles=handles, loc="lower left", frameon=False, fontsize=9, title="Gap score (quintiles)",
              title_fontsize=9.5, labelcolor=INK_2)
    fig.text(0.01, 0.01, CREDITS, fontsize=6.5, color=INK_2, wrap=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_DIR / "gap_map.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("docs/screenshots/gap_map.png")


def draw_before_after(con):
    """Left: 10 raw register rows (German text). Right: the matching planning-area rows."""
    raw = con.execute("""
        select
            r.street_raw || ' ' || r.house_number_raw as "Straße + Nr.",
            r.postcode_raw as "PLZ",
            r.city_raw as "Ort",
            r.latitude_raw as "Breitengrad",
            r.longitude_raw as "Längengrad",
            r.power_kw_raw as "Nennleistung [kW]",
            r.commissioning_date_raw as "Inbetriebnahmedatum",
            c.area_id
        from raw.charging_register r
        join main.stg_charge_points c on trim(r.station_id) = c.charge_point_id
        join main.mart_area_gap_score m on c.area_id = m.area_id
        where m.gap_rank <= 40
        qualify row_number() over (partition by c.area_id order by c.charge_point_id) = 1
        order by m.gap_rank
        limit 10
    """).df()

    mart = con.execute(f"""
        select
            area_name as "Planning area",
            district_name as "District",
            cast(residents as integer) as "Residents",
            cast(n_charge_points as integer) as "Charge points",
            round(charge_points_per_1000, 2) as "per 1,000 res.",
            cast(round(coverage_share * 100) as integer) || ' %' as "Coverage 300 m",
            cast(n_operators as integer) as "Operators",
            round(gap_score, 2) as "Gap score",
            gap_rank as "Rank"
        from main.mart_area_gap_score
        where area_id in ({", ".join("'" + a + "'" for a in raw["area_id"])})
        order by gap_rank
    """).df()
    raw = raw.drop(columns="area_id")

    fig, (ax_left, ax_right) = plt.subplots(1, 2, figsize=(22, 3.9), dpi=150,
                                            gridspec_kw={"width_ratios": [1.15, 1]})
    for ax, frame, title in [
        (ax_left, raw, "Before: raw register rows (German headers, decimal commas, address text)"),
        (ax_right, mart, "After: one clean row per planning area in mart_area_gap_score"),
    ]:
        ax.set_axis_off()
        table = ax.table(cellText=frame.astype(str).values, colLabels=list(frame.columns),
                         loc="upper center", cellLoc="left", colLoc="left")
        table.auto_set_font_size(False)
        table.set_fontsize(8.5)
        table.scale(1, 1.55)
        for (row, _col), cell in table.get_celld().items():
            cell.set_edgecolor("#e7e7e7")
            cell.set_linewidth(0.6)
            if row == 0:
                cell.set_text_props(color=INK, weight="bold")
                cell.set_facecolor("#f9f9f9")
            else:
                cell.set_text_props(color=INK)
        table.auto_set_column_width(list(range(len(frame.columns))))
        ax.set_title(title, loc="left", fontsize=12, color=INK)
    fig.text(0.01, 0.01, "Operator names are left out on purpose. " + CREDITS, fontsize=6.5, color=INK_2)
    fig.savefig(OUT_DIR / "before_after.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("docs/screenshots/before_after.png")


def main():
    con = connect()
    draw_gap_map(con)
    draw_before_after(con)
    con.close()


if __name__ == "__main__":
    main()
