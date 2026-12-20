"""Export the dbt marts to small CSV files for Power BI and Excel.

Writes:
  bi/data/area_gap_score.csv     one row per planning area (no geometry)
  bi/data/backtest.csv           backtest rows per planning area
  bi/data/backtest_summary.csv   rule vs baseline numbers (written by evaluate_backtest.py)
  bi/data/kpi_cards.csv          the four headline numbers for the card row
  excel/top20_sites.csv          the 20 candidate areas for the business case

Operator names are never exported; only operator counts and HHI.

Usage:
    python scripts/export_marts.py
"""

from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = REPO_ROOT / "data" / "warehouse.duckdb"
BI_DATA = REPO_ROOT / "bi" / "data"
EXCEL_DIR = REPO_ROOT / "excel"


def connect():
    """Open the warehouse read-only and load the spatial extension."""
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    con.execute("load spatial")
    return con


def export_query(con, sql, path, encoding="utf-8"):
    """Run a query and save the result as UTF-8 CSV (Berlin umlauts stay intact).
    The Excel file gets a byte-order mark (utf-8-sig) so Excel reads umlauts correctly."""
    frame = con.execute(sql).df()
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding=encoding, lineterminator="\n")
    print(f"{path.relative_to(REPO_ROOT)}: {len(frame)} rows")
    return frame


def main():
    con = connect()

    # 1. Area table for the dashboard (all 542 areas).
    #    Colour columns for the dashboard: one neutral grey ramp for the gap score
    #    (four equal-count bands, darker = bigger gap) and one orange accent for the top-20.
    export_query(con, """
        select
            *,
            case when is_top20 then 'Top-20 gap area' else 'Other area' end as candidate,
            case
                when is_top20 then '#F47230'
                when not is_scored then '#EFEFEF'
                else case ntile(4) over (partition by is_scored order by gap_score)
                    when 1 then '#D9D9D9' when 2 then '#B3B3B3' when 3 then '#8C8C8C' else '#595959'
                end
            end as map_colour,
            case
                when is_top20 then '1 Top-20 gap'
                when not is_scored then '6 Not scored'
                else case ntile(4) over (partition by is_scored order by gap_score)
                    when 4 then '2 Large gap' when 3 then '3 Medium gap'
                    when 2 then '4 Small gap' else '5 Well supplied'
                end
            end as gap_band,
            case when is_top20 then '#F47230' else '#A6A6A6' end as accent_colour
        from main.mart_area_gap_score
        order by area_id
    """, BI_DATA / "area_gap_score.csv")

    # 2. Backtest table.
    export_query(con, """
        select * from main.mart_backtest order by area_id
    """, BI_DATA / "backtest.csv")

    # 3. Headline numbers for the card row.
    export_query(con, """
        select
            cast(sum(n_charge_points) as integer) as public_charge_points,
            cast(sum(n_stations) as integer) as charging_stations,
            round(1000.0 * sum(n_charge_points) / sum(residents), 2) as charge_points_per_1000_residents,
            cast(sum(case when n_charge_points = 0 then 1 else 0 end) as integer) as areas_with_zero_charge_points,
            round(median(coverage_share), 3) as median_coverage_share,
            (select count(*) from main.stg_charge_points_excluded) as excluded_outside_berlin
        from main.mart_area_gap_score
    """, BI_DATA / "kpi_cards.csv")

    # 4. The 20 candidate areas for the Excel business case.
    export_query(con, """
        select
            gap_rank, area_id, area_name, district_name, gap_score, residents,
            n_charge_points, coverage_share, n_operators, hhi
        from main.mart_area_gap_score
        where is_top20
        order by gap_rank
    """, EXCEL_DIR / "top20_sites.csv", encoding="utf-8-sig")

    con.close()


if __name__ == "__main__":
    main()
