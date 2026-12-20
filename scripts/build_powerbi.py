"""Write the Power BI project (semantic model + one report page) as plain files.

The project skeleton (bi/berlin_ev_charging_gap.pbip) was saved once from Power BI
Desktop; this script adds:
  - the semantic model: a DataFolder parameter, two import tables read from bi/data/*.csv
    (types set with the en-US culture so "2.06" stays 2.06 on any PC), and the measures
  - one 16:9 report page: title, district slicer, four KPI cards, the planning-area Shape Map,
    the top-20 table, supply vs demand scatter, backtest bar chart and a source footnote

Open bi/berlin_ev_charging_gap.pbip in Power BI Desktop and press Refresh to load the data.

Usage:
    python scripts/build_powerbi.py --data-folder "C:\\your\\path\\berlin-ev-charging-coverage-gap-mart\\bi\\data\\"
"""

import argparse
import json
import shutil
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BI_DIR = REPO_ROOT / "bi"
MODEL_DIR = BI_DIR / "berlin_ev_charging_gap.SemanticModel" / "definition"
REPORT_DIR = BI_DIR / "berlin_ev_charging_gap.Report" / "definition"
MAP_FILE = BI_DIR / "maps" / "berlin_lor_2021.json"  # written by scripts/export_map.py
PAGE_NAME = "f7789be73a9e8ebc0d1e"
VISUAL_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.8.0/schema.json"

# Colours: one neutral grey family, one orange accent used only for "top-20 gap".
INK = "#191919"
INK_2 = "#666666"
NEUTRAL = "#8C8C8C"
ACCENT = "#F47230"


def tag():
    """A fresh lineage tag (Power BI uses these to track objects)."""
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Semantic model (TMDL)
# ---------------------------------------------------------------------------
AREA_COLUMNS = [
    # (name, M type, TMDL data type, format string or None, summarize)
    ("area_id", "type text", "string", None, "none"),
    ("area_name", "type text", "string", None, "none"),
    ("region_name", "type text", "string", None, "none"),
    ("district_id", "type text", "string", None, "none"),
    ("district_name", "type text", "string", None, "none"),
    ("area_km2", "type number", "double", "0.00", "sum"),
    ("centroid_x", "type number", "double", "0", "sum"),
    ("centroid_y", "type number", "double", "0", "sum"),
    ("residents", "Int64.Type", "int64", "#,0", "sum"),
    ("residents_per_km2", "type number", "double", "#,0", "sum"),
    ("traffic_vehicle_km_per_km2", "type number", "double", "#,0", "sum"),
    ("n_supermarkets", "Int64.Type", "int64", "0", "sum"),
    ("n_shopping", "Int64.Type", "int64", "0", "sum"),
    ("n_parking", "Int64.Type", "int64", "0", "sum"),
    ("stops_per_km2", "type number", "double", "0.0", "sum"),
    ("n_stations", "Int64.Type", "int64", "0", "sum"),
    ("n_charge_points", "Int64.Type", "int64", "0", "sum"),
    ("total_kw", "type number", "double", "#,0", "sum"),
    ("charge_points_per_1000", "type number", "double", "0.00", "sum"),
    ("kw_per_1000", "type number", "double", "0.0", "sum"),
    ("n_operators", "Int64.Type", "int64", "0", "sum"),
    ("hhi", "type number", "double", "#,0", "sum"),
    ("coverage_share", "type number", "double", "0%", "sum"),
    ("is_scored", "type logical", "boolean", None, "none"),
    ("demand_index", "type number", "double", "0.00", "sum"),
    ("supply_index", "type number", "double", "0.00", "sum"),
    ("gap_score", "type number", "double", "0.00", "sum"),
    ("gap_rank", "Int64.Type", "int64", "0", "none"),
    ("is_top20", "type logical", "boolean", None, "none"),
    ("candidate", "type text", "string", None, "none"),
    ("map_colour", "type text", "string", None, "none"),
    ("gap_band", "type text", "string", None, "none"),
    ("accent_colour", "type text", "string", None, "none"),
]

BACKTEST_COLUMNS = [
    ("ranking", "type text", "string", None, "none"),
    ("precision_at_50", "type number", "double", "0%", "sum"),
    ("spearman", "type number", "double", "0.00", "sum"),
    ("roc_auc", "type number", "double", "0.00", "sum"),
]

AREA_MEASURES = [
    ("Public charge points", "SUM ( Areas[n_charge_points] )", "#,0"),
    ("Charge points per 1,000 residents",
     "DIVIDE ( SUM ( Areas[n_charge_points] ) * 1000, SUM ( Areas[residents] ) )", "0.00"),
    ("Areas with zero charge points",
     "CALCULATE ( COUNTROWS ( Areas ), Areas[n_charge_points] = 0 ) + 0", "#,0"),
    ("Median coverage within 300 m", "MEDIAN ( Areas[coverage_share] )", "0%"),
]


def m_source(file_name, columns, boolean_columns=()):
    """Power Query (M) that reads one CSV and sets types with the en-US culture."""
    types = ", ".join(f'{{"{name}", {mtype}}}' for name, mtype, *_ in columns if mtype != "type logical")
    lines = [
        "let",
        f'    Source = Csv.Document(File.Contents(DataFolder & "{file_name}"), '
        f'[Delimiter=",", Columns={len(columns)}, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
        "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
        f'    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US"),',
    ]
    step = "Typed"
    if boolean_columns:
        transforms = ", ".join(f'{{"{c}", each _ = "True", type logical}}' for c in boolean_columns)
        lines.append(f"    Logical = Table.TransformColumns(Typed, {{{transforms}}})")
        step = "Logical"
    else:
        lines[-1] = lines[-1].rstrip(",")
    lines += ["in", f"    {step}"]
    return lines


def table_tmdl(name, file_name, columns, measures=(), boolean_columns=()):
    out = [f"table {quote(name)}", f"\tlineageTag: {tag()}", ""]
    for m_name, expression, fmt in measures:
        out += [f"\tmeasure {quote(m_name)} = {expression}", f"\t\tformatString: {fmt}",
                f"\t\tlineageTag: {tag()}", ""]
    for col, _mtype, dtype, fmt, summarize in columns:
        out += [f"\tcolumn {col}", f"\t\tdataType: {dtype}"]
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        out += [f"\t\tlineageTag: {tag()}", f"\t\tsummarizeBy: {summarize}", f"\t\tsourceColumn: {col}", "",
                "\t\tannotation SummarizationSetBy = Automatic", ""]
    out += [f"\tpartition {quote(name)} = m", "\t\tmode: import", "\t\tsource ="]
    out += ["\t\t\t\t" + line for line in m_source(file_name, columns, boolean_columns)]
    out += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)


def quote(name):
    return f"'{name}'" if any(ch in name for ch in " ,-") else name


# Neutral example path written into the shared project; pass --data-folder for your own PC.
EXAMPLE_DATA_FOLDER = "C:\\path\\to\\berlin-ev-charging-coverage-gap-mart\\bi\\data\\"


def write_model(data_folder):
    expressions = "\n".join([
        f'expression DataFolder = "{data_folder}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
        f"\tlineageTag: {tag()}",
        "",
        "\tannotation PBI_ResultType = Text",
        "",
    ])
    (MODEL_DIR / "expressions.tmdl").write_text(expressions, encoding="utf-8")

    tables_dir = MODEL_DIR / "tables"
    if tables_dir.exists():
        shutil.rmtree(tables_dir)
    tables_dir.mkdir()
    (tables_dir / "Areas.tmdl").write_text(
        table_tmdl("Areas", "area_gap_score.csv", AREA_COLUMNS, AREA_MEASURES, ("is_scored", "is_top20")),
        encoding="utf-8")
    (tables_dir / "Backtest summary.tmdl").write_text(
        table_tmdl("Backtest summary", "backtest_summary.csv", BACKTEST_COLUMNS), encoding="utf-8")

    model = "\n".join([
        "model Model",
        "\tculture: en-US",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tsourceQueryCulture: en-US",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
        "annotation __PBI_TimeIntelligenceEnabled = 0",
        "",
        'annotation PBI_ProTooling = ["DevMode"]',
        "",
        "ref table Areas",
        "ref table 'Backtest summary'",
        "",
        "ref cultureInfo en-US",
        "",
    ])
    (MODEL_DIR / "model.tmdl").write_text(model, encoding="utf-8")


# ---------------------------------------------------------------------------
# Report page (PBIR JSON)
# ---------------------------------------------------------------------------
def lit(value):
    """A literal value as Power BI stores it in visual properties."""
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (int, float)):
        text = f"{value}D"
    else:
        text = "'" + str(value).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": text}}}


def colour(hex_code):
    return {"solid": {"color": lit(hex_code)}}


def col(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def measure(entity, prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def agg(entity, prop, function=0):
    """Aggregated column (0 = Sum, 3 = Min)."""
    return {"Aggregation": {"Expression": col(entity, prop), "Function": function}}


def projection(field, query_ref, name=None):
    item = {"field": field, "queryRef": query_ref, "nativeQueryRef": name or query_ref.split(".")[-1]}
    if name:
        item["displayName"] = name
    return item


def title(text, size=11):
    return {
        "title": [{"properties": {
            "show": lit(True), "text": lit(text), "fontColor": colour(INK), "fontSize": lit(size),
        }}],
    }


def container(name, x, y, w, h, z, visual, filter_config=None):
    result = {
        "$schema": VISUAL_SCHEMA,
        "name": name,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": visual,
    }
    if filter_config:
        result["filterConfig"] = filter_config
    return result


def textbox(name, x, y, w, h, z, text, size, bold=False, colour_hex=INK):
    style = {"fontSize": f"{size}pt", "color": colour_hex}
    if bold:
        style["fontWeight"] = "bold"
    return container(name, x, y, w, h, z, {
        "visualType": "textbox",
        "objects": {"general": [{"properties": {"paragraphs": [
            {"textRuns": [{"value": text, "textStyle": style}]}]}}]},
        "visualContainerObjects": {"background": [{"properties": {"show": lit(False)}}]},
    })


def card(name, x, y, w, h, z, measure_name):
    return container(name, x, y, w, h, z, {
        "visualType": "card",
        "query": {"queryState": {"Values": {"projections": [
            projection(measure("Areas", measure_name), f"Areas.{measure_name}")]}}},
        "objects": {
            "labels": [{"properties": {"color": colour(INK), "fontSize": lit(24)}}],
            "categoryLabels": [{"properties": {"show": lit(True), "color": colour(INK_2), "fontSize": lit(10)}}],
        },
        "visualContainerObjects": {
            "border": [{"properties": {"show": lit(True), "color": colour("#E7E7E7"), "radius": lit(4)}}],
        },
    })


def field_colour(entity, prop):
    """Colour each point from a column that holds a hex code (Format style: field value)."""
    return [{
        "properties": {"fill": {"solid": {"color": {"expr": agg(entity, prop, 3)}}}},
        "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]},
    }]


def axis(show, title_text=None, start=None, end=None):
    props = {"show": lit(show), "labelColor": colour(INK_2), "fontSize": lit(9)}
    if title_text:
        props.update({"showAxisTitle": lit(True), "titleText": lit(title_text), "titleColor": colour(INK_2),
                      "titleFontSize": lit(9)})
    else:
        props["showAxisTitle"] = lit(False)
    if start is not None:
        props["start"] = lit(start)
        props["end"] = lit(end)
    if show:
        props.update({"gridlineShow": lit(True), "gridlineColor": colour("#E7E7E7"), "gridlineThickness": lit(1)})
    return [{"properties": props}]


# Gap bands on the map: a grey ramp (darker = bigger gap) and the orange accent for the top-20.
GAP_BAND_COLOURS = {
    "1 Top-20 gap": ACCENT,
    "2 Large gap": "#595959",
    "3 Medium gap": "#8C8C8C",
    "4 Small gap": "#B3B3B3",
    "5 Well supplied": "#D9D9D9",
    "6 Not scored": "#F2F2F2",
}


def map_key(name, x, y, w, h, z):
    """A one-line colour key under the map: a coloured square plus a label per gap band."""
    runs = []
    for band, hex_code in GAP_BAND_COLOURS.items():
        runs.append({"value": "\u25a0 ", "textStyle": {"fontSize": "10pt", "color": hex_code}})
        runs.append({"value": band.split(" ", 1)[1] + "    ", "textStyle": {"fontSize": "8pt", "color": INK_2}})
    return container(name, x, y, w, h, z, {
        "visualType": "textbox",
        "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": runs}]}}]},
        "visualContainerObjects": {"background": [{"properties": {"show": lit(False)}}]},
    })


def shape_map(name, x, y, w, h, z):
    """Interactive map of the 542 planning areas (custom TopoJSON), coloured by gap band."""
    tooltips = [
        (col("Areas", "area_name"), "Areas.area_name", "Planning area"),
        (col("Areas", "district_name"), "Areas.district_name", "District"),
        (col("Areas", "gap_band"), "Areas.gap_band", "Gap band"),
        (agg("Areas", "gap_score"), "Sum(Areas.gap_score)", "Gap score"),
        (agg("Areas", "residents"), "Sum(Areas.residents)", "Residents"),
        (agg("Areas", "n_charge_points"), "Sum(Areas.n_charge_points)", "Charge points"),
        (agg("Areas", "coverage_share"), "Sum(Areas.coverage_share)", "Coverage 300 m"),
    ]
    return container(name, x, y, w, h, z, {
        "visualType": "shapeMap",
        "query": {"queryState": {
            "Category": {"projections": [projection(col("Areas", "area_id"), "Areas.area_id", "Planning area id")]},
            "Tooltips": {"projections": [projection(f, q, n) for f, q, n in tooltips]},
        }},
        "objects": {
            "shape": [{"properties": {
                "map": {"geoJson": {
                    "type": lit("packaged"),
                    "name": lit(MAP_FILE.name),
                    "content": {"expr": {"ResourcePackageItem": {
                        "PackageName": "RegisteredResources", "PackageType": 1, "ItemName": MAP_FILE.name}}},
                }},
                "projectionEnum": lit("mercator"),
            }}],
            # Each area takes its colour from the map_colour column (grey gap band or orange top-20).
            # A legend field would group the areas, which this visual does not colour reliably.
            "dataPoint": field_colour("Areas", "map_colour"),
        },
        "visualContainerObjects": title(
            "Where is Berlin short of chargers? Planning areas by gap score (hover for details)"),
        "drillFilterOtherVisuals": True,
    })


def register_map_file():
    """Copy the TopoJSON into the report and list it as a registered resource."""
    resources = REPORT_DIR.parent / "StaticResources" / "RegisteredResources"
    if resources.exists():
        shutil.rmtree(resources)
    resources.mkdir(parents=True)
    shutil.copyfile(MAP_FILE, resources / MAP_FILE.name)

    report_file = REPORT_DIR / "report.json"
    report = json.loads(report_file.read_text(encoding="utf-8"))
    packages = [p for p in report.get("resourcePackages", []) if p["name"] != "RegisteredResources"]
    packages.append({
        "name": "RegisteredResources",
        "type": "RegisteredResources",
        "items": [{"name": MAP_FILE.name, "path": MAP_FILE.name, "type": "ShapeMap"}],
    })
    report["resourcePackages"] = packages
    report_file.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


def top20_table(name, x, y, w, h, z):
    columns = [
        (col("Areas", "gap_rank"), "Areas.gap_rank", "Rank"),
        (col("Areas", "area_name"), "Areas.area_name", "Planning area"),
        (col("Areas", "district_name"), "Areas.district_name", "District"),
        (agg("Areas", "gap_score"), "Sum(Areas.gap_score)", "Gap score"),
        (agg("Areas", "coverage_share"), "Sum(Areas.coverage_share)", "Coverage 300 m"),
        (agg("Areas", "n_operators"), "Sum(Areas.n_operators)", "Operators"),
        (agg("Areas", "hhi"), "Sum(Areas.hhi)", "HHI"),
    ]
    filter_def = {
        "name": "candidateFilter",
        "field": col("Areas", "candidate"),
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "a", "Entity": "Areas", "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "a"}}, "Property": "candidate"}}],
                "Values": [[{"Literal": {"Value": "'Top-20 gap area'"}}]],
            }}}],
        },
    }
    return container(name, x, y, w, h, z, {
        "visualType": "tableEx",
        "query": {
            "queryState": {"Values": {"projections": [projection(f, q, n) for f, q, n in columns]}},
            "sortDefinition": {"sort": [{"field": col("Areas", "gap_rank"), "direction": "Ascending"}]},
        },
        "objects": {
            "columnHeaders": [{"properties": {"fontColor": colour(INK), "backColor": colour("#F9F9F9")}}],
            "values": [{"properties": {"fontColor": colour(INK), "fontSize": lit(9)}}],
            "total": [{"properties": {"totals": lit(False)}}],
        },
        "visualContainerObjects": title("Top-20 candidate areas: big demand, few chargers (no operator names)"),
    }, filter_config={"filters": [filter_def]})


def supply_demand(name, x, y, w, h, z):
    return container(name, x, y, w, h, z, {
        "visualType": "scatterChart",
        "query": {"queryState": {
            "Category": {"projections": [projection(col("Areas", "area_name"), "Areas.area_name", "Planning area")]},
            "X": {"projections": [projection(agg("Areas", "demand_index"), "Sum(Areas.demand_index)",
                                             "Demand index (z-score)")]},
            "Y": {"projections": [projection(agg("Areas", "supply_index"),
                                             "Sum(Areas.supply_index)", "Supply index (z-score)")]},
        }},
        "objects": {
            "dataPoint": field_colour("Areas", "accent_colour"),
            "categoryAxis": axis(True, "Demand index (z-score, higher = more demand)"),
            "valueAxis": axis(True, "Supply index (z-score)"),
            "legend": [{"properties": {"show": lit(False)}}],
        },
        "visualContainerObjects": title("Supply vs demand: top-20 areas (orange) have high demand, low supply"),
    })


def backtest_bar(name, x, y, w, h, z):
    return container(name, x, y, w, h, z, {
        "visualType": "clusteredBarChart",
        "query": {
            "queryState": {
                "Category": {"projections": [projection(col("Backtest summary", "ranking"),
                                                        "Backtest summary.ranking", "Ranking")]},
                "Y": {"projections": [projection(agg("Backtest summary", "precision_at_50"),
                                                 "Sum(Backtest summary.precision_at_50)",
                                                 "Share of top-50 areas with a new charger")]},
            },
            "sortDefinition": {"sort": [{"field": agg("Backtest summary", "precision_at_50"),
                                         "direction": "Descending"}]},
        },
        "objects": {
            "dataPoint": [{"properties": {"fill": colour(NEUTRAL)}}],
            "labels": [{"properties": {"show": lit(True), "color": colour(INK), "labelDisplayUnits": lit(1),
                                       "labelPrecision": lit(0)}}],
            "categoryAxis": axis(True),
            "valueAxis": axis(True, "Top-50 areas with a new charger, 2023-26 (%)", 0.8, 1.0),
        },
        "visualContainerObjects": title("Backtest: the 2022 score did not beat a residents-only ranking"),
    })


def slicer(name, x, y, w, h, z):
    return container(name, x, y, w, h, z, {
        "visualType": "slicer",
        "query": {"queryState": {"Values": {"projections": [
            projection(col("Areas", "district_name"), "Areas.district_name", "District")]}}},
        "objects": {
            "data": [{"properties": {"mode": lit("Dropdown")}}],
            "header": [{"properties": {"show": lit(True), "fontColor": colour(INK_2), "text": lit("District")}}],
        },
    })


def write_report():
    page_dir = REPORT_DIR / "pages" / PAGE_NAME
    visuals_dir = page_dir / "visuals"
    if visuals_dir.exists():
        shutil.rmtree(visuals_dir)
    visuals_dir.mkdir(parents=True)

    page = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
        "name": PAGE_NAME,
        "displayName": "Charging gap",
        "displayOption": "FitToPage",
        "height": 720,
        "width": 1280,
        "objects": {"background": [{"properties": {"color": colour("#FFFFFF"), "transparency": lit(0)}}]},
    }
    (page_dir / "page.json").write_text(json.dumps(page, indent=2, ensure_ascii=False), encoding="utf-8")

    # Grid: 20 px margins, 16 px gutters. Read order: title + slicer, KPI cards,
    # map (left), table (right), then the evidence charts, then the footnote.
    footnote = ("Sources: Bundesnetzagentur Ladesäulenregister 2026-12-08 (CC BY 4.0) · Amt für Statistik "
                "Berlin-Brandenburg, LOR 2021 (CC BY 3.0 DE) · SenStadt MSS residents 31.12.2024 · "
                "Umweltatlas DTV 2019 · © OpenStreetMap contributors (ODbL)")
    visuals = [
        textbox("title", 20, 8, 840, 50, 1000, "Where is Berlin short of public chargers?", 20, bold=True),
        slicer("districtSlicer", 900, 8, 360, 52, 2000),
        card("kpiChargePoints", 20, 66, 298, 84, 3000, "Public charge points"),
        card("kpiPer1000", 334, 66, 298, 84, 4000, "Charge points per 1,000 residents"),
        card("kpiZeroAreas", 648, 66, 298, 84, 5000, "Areas with zero charge points"),
        card("kpiCoverage", 962, 66, 298, 84, 6000, "Median coverage within 300 m"),
        shape_map("gapMap", 20, 166, 520, 478, 7000),
        map_key("mapKey", 20, 646, 520, 28, 7500),
        top20_table("top20Table", 556, 166, 704, 250, 8000),
        supply_demand("supplyDemand", 556, 432, 344, 240, 9000),
        backtest_bar("backtestBar", 916, 432, 344, 240, 10000),
        textbox("footnote", 20, 680, 1240, 36, 11000, footnote, 7, colour_hex=INK_2),
    ]
    for visual in visuals:
        folder = visuals_dir / visual["name"]
        folder.mkdir()
        (folder / "visual.json").write_text(json.dumps(visual, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Write the Power BI project files.")
    parser.add_argument("--data-folder", default=EXAMPLE_DATA_FOLDER,
                        help="Folder with the exported CSV files, ending with a backslash.")
    args = parser.parse_args()
    write_model(args.data_folder)
    register_map_file()
    write_report()
    print("Power BI project files written to bi/")


if __name__ == "__main__":
    main()
