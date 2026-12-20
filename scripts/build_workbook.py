"""Build the Excel business case for the top-20 candidate areas.

Creates excel/charging_site_business_case.xlsx with four sheets:
  Inputs    every assumption in one table, each labelled as an illustrative assumption
  Sites     the 20 areas from excel/top20_sites.csv + a use uplift factor (formula)
  CashFlow  10-year cash flow per site with NPV, cumulative cash and payback year (formulas)
  Results   filled by the RunAllScenarios macro (NPV and payback per scenario)

The macro (excel/scenario_runner.bas) is added afterwards in Excel desktop,
which saves the file as .xlsm.

Usage:
    python scripts/build_workbook.py
"""

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

REPO_ROOT = Path(__file__).resolve().parents[1]
EXCEL_DIR = REPO_ROOT / "excel"
SITES_CSV = EXCEL_DIR / "top20_sites.csv"
OUT_FILE = EXCEL_DIR / "charging_site_business_case.xlsx"

N_SITES = 20
YEARS = 10
ILLUSTRATIVE = "illustrative assumption"

BOLD = Font(bold=True)
TITLE = Font(bold=True, size=14)
NOTE = Font(italic=True, color="666666")
HEADER_FILL = PatternFill("solid", fgColor="E7E7E7")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")

# Assumptions: (label, low, base, high, unit, number format). All are illustrative.
ASSUMPTIONS = [
    ("Hardware + grid connection cost per 150 kW charger", 120000, 120000, 120000, "EUR, once", "#,##0"),
    ("Charging sessions per day per charger", 4, 8, 14, "sessions/day", "0.0"),
    ("Energy per session", 30, 30, 30, "kWh/session", "0"),
    ("Gross margin per kWh", 0.25, 0.25, 0.25, "EUR/kWh", "0.00"),
    ("Yearly operating cost (maintenance, backend, lease)", 9000, 9000, 9000, "EUR/year", "#,##0"),
    ("Discount rate", 0.07, 0.07, 0.07, "per year", "0.0%"),
    ("Horizon", YEARS, YEARS, YEARS, "years", "0"),
    ("Use uplift per gap score point above the top-20 average", 0.10, 0.10, 0.10, "share", "0.00"),
    ("Lowest allowed uplift factor", 0.8, 0.8, 0.8, "factor", "0.00"),
    ("Highest allowed uplift factor", 1.3, 1.3, 1.3, "factor", "0.00"),
]
# Row of each assumption on the Inputs sheet (table starts on row 7).
FIRST_INPUT_ROW = 7
ROW = {key: FIRST_INPUT_ROW + i for i, key in enumerate(
    ["capex", "sessions", "kwh", "margin", "opex", "rate", "horizon", "uplift", "uplift_min", "uplift_max"])}


def active(key):
    """Absolute reference to the active-scenario value of an assumption (column F)."""
    return f"Inputs!$F${ROW[key]}"


def build_inputs(wb):
    ws = wb.active
    ws.title = "Inputs"
    ws["A1"] = "Charging site business case: inputs"
    ws["A1"].font = TITLE
    ws["A2"] = ("Every number on this sheet is an illustrative assumption for a planning exercise, "
                "not market data. Change the yellow cells to test your own values.")
    ws["A2"].font = NOTE

    # Scenario selector: read by the CHOOSE formulas in column F.
    ws["A4"] = "Scenario"
    ws["A4"].font = BOLD
    ws["B4"] = "Base"
    ws["B4"].fill = INPUT_FILL
    validation = DataValidation(type="list", formula1='"Low,Base,High"', allow_blank=False)
    ws.add_data_validation(validation)
    validation.add("B4")
    ws["A5"] = "Scenario number"
    ws["B5"] = '=MATCH(B4,{"Low","Base","High"},0)'
    wb.defined_names["ScenarioCell"] = DefinedName("ScenarioCell", attr_text="Inputs!$B$4")

    headers = ["Assumption", "Low", "Base", "High", "Unit", "Active value", "Source"]
    for col, text in enumerate(headers, start=1):
        cell = ws.cell(row=FIRST_INPUT_ROW - 1, column=col, value=text)
        cell.font = BOLD
        cell.fill = HEADER_FILL

    for i, (label, low, base, high, unit, fmt) in enumerate(ASSUMPTIONS):
        row = FIRST_INPUT_ROW + i
        ws.cell(row=row, column=1, value=label)
        for col, value in zip((2, 3, 4), (low, base, high)):
            cell = ws.cell(row=row, column=col, value=value)
            cell.number_format = fmt
            cell.fill = INPUT_FILL
        ws.cell(row=row, column=5, value=unit)
        active_cell = ws.cell(row=row, column=6, value=f"=CHOOSE($B$5,B{row},C{row},D{row})")
        active_cell.number_format = fmt
        ws.cell(row=row, column=7, value=ILLUSTRATIVE)

    ws.column_dimensions["A"].width = 56
    for col in "BCDF":
        ws.column_dimensions[col].width = 13
    ws.column_dimensions["E"].width = 14
    ws.column_dimensions["G"].width = 24
    return ws


def build_sites(wb):
    ws = wb.create_sheet("Sites")
    headers = ["Rank", "Area id", "Area", "District", "Gap score", "Residents", "Charge points",
               "Coverage 300 m", "Operators", "HHI", "Use uplift factor", "Sessions per day"]
    for col, text in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=text)
        cell.font = BOLD
        cell.fill = HEADER_FILL

    with open(SITES_CSV, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != N_SITES:
        raise ValueError(f"expected {N_SITES} sites, found {len(rows)}")

    for i, site in enumerate(rows):
        r = 2 + i
        values = [int(site["gap_rank"]), site["area_id"], site["area_name"], site["district_name"],
                  float(site["gap_score"]), int(float(site["residents"])), int(float(site["n_charge_points"])),
                  float(site["coverage_share"]), int(float(site["n_operators"])),
                  float(site["hhi"]) if site["hhi"] else None]
        for col, value in enumerate(values, start=1):
            ws.cell(row=r, column=col, value=value)
        ws.cell(row=r, column=8).number_format = "0%"
        ws.cell(row=r, column=5).number_format = "0.00"
        # Uplift: 1 + uplift per point x (score - top-20 average), kept between the min and max.
        ws.cell(row=r, column=11, value=(
            f"=MIN({active('uplift_max')},MAX({active('uplift_min')},"
            f"1+{active('uplift')}*(E{r}-AVERAGE($E$2:$E${N_SITES + 1}))))"
        )).number_format = "0.00"
        ws.cell(row=r, column=12, value=f"={active('sessions')}*K{r}").number_format = "0.0"

    widths = {"A": 7, "B": 11, "C": 26, "D": 28, "E": 10, "F": 10, "G": 13, "H": 14, "I": 10, "J": 8,
              "K": 16, "L": 16}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "C2"
    return ws


def build_cashflow(wb):
    ws = wb.create_sheet("CashFlow")
    ws["A1"] = "10-year cash flow per site (EUR)"
    ws["A1"].font = TITLE
    ws["A3"] = "Scenario in use"
    ws["B3"] = "=Inputs!B4"
    ws["B3"].font = BOLD

    # Header row 5: Rank, Area, Year 0..10, NPV, Payback year.
    first_row, header_row = 6, 5
    ws.cell(row=header_row, column=1, value="Rank")
    ws.cell(row=header_row, column=2, value="Area")
    for year in range(YEARS + 1):
        ws.cell(row=header_row, column=3 + year, value=year)  # numeric year, used in formulas
    ws.cell(row=header_row, column=14, value="NPV")
    ws.cell(row=header_row, column=15, value="Payback year")
    for col in range(1, 16):
        ws.cell(row=header_row, column=col).font = BOLD
        ws.cell(row=header_row, column=col).fill = HEADER_FILL
    ws.cell(row=header_row - 1, column=3, value="Year →")

    # Cumulative block below the yearly cash flows.
    cum_header = first_row + N_SITES + 2
    ws.cell(row=cum_header - 1, column=1, value="Cumulative cash (EUR)").font = BOLD
    ws.cell(row=cum_header, column=1, value="Rank").font = BOLD
    ws.cell(row=cum_header, column=2, value="Area").font = BOLD
    for year in range(YEARS + 1):
        cell = ws.cell(row=cum_header, column=3 + year, value=year)
        cell.font = BOLD
        cell.fill = HEADER_FILL

    for i in range(N_SITES):
        r = first_row + i
        site_row = 2 + i
        cum_r = cum_header + 1 + i
        ws.cell(row=r, column=1, value=f"=Sites!A{site_row}")
        ws.cell(row=r, column=2, value=f"=Sites!C{site_row}")
        # Year 0: build cost (negative).
        ws.cell(row=r, column=3, value=f"=-{active('capex')}").number_format = "#,##0"
        # Years 1..10: sessions x 365 x kWh x margin - opex, only inside the horizon.
        for year in range(1, YEARS + 1):
            col = 3 + year
            letter = ws.cell(row=header_row, column=col).column_letter
            ws.cell(row=r, column=col, value=(
                f"=IF({letter}${header_row}<={active('horizon')},"
                f"Sites!$L{site_row}*365*{active('kwh')}*{active('margin')}-{active('opex')},0)"
            )).number_format = "#,##0"
        # NPV: year 0 plus the discounted years 1..10.
        ws.cell(row=r, column=14, value=f"=C{r}+NPV({active('rate')},D{r}:M{r})").number_format = "#,##0"
        # Cumulative cash per year.
        ws.cell(row=cum_r, column=1, value=f"=A{r}")
        ws.cell(row=cum_r, column=2, value=f"=B{r}")
        ws.cell(row=cum_r, column=3, value=f"=C{r}").number_format = "#,##0"
        for year in range(1, YEARS + 1):
            col = 3 + year
            prev = ws.cell(row=cum_r, column=col - 1).column_letter
            this = ws.cell(row=r, column=col).column_letter
            ws.cell(row=cum_r, column=col, value=f"={prev}{cum_r}+{this}{r}").number_format = "#,##0"
        # Payback year: first year where cumulative cash is 0 or more (MATCH on TRUE).
        ws.cell(row=r, column=15, value=(
            f'=IFERROR(INDEX($C${cum_header}:$M${cum_header},'
            f'MATCH(TRUE,INDEX(C{cum_r}:M{cum_r}>=0,0),0)),"none in 10 years")'
        ))

    ws.column_dimensions["B"].width = 24
    for col in range(3, 16):
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = 11
    ws.column_dimensions["O"].width = 17
    ws.freeze_panes = "C6"
    return ws


def build_results(wb):
    ws = wb.create_sheet("Results")
    ws["A1"] = "Results per scenario (filled by the Run all scenarios button)"
    ws["A1"].font = TITLE
    ws["A2"] = "Last run"
    ws["B2"] = "not run yet"
    headers = ["Rank", "Area", "District", "NPV Low", "NPV Base", "NPV High",
               "Payback Low", "Payback Base", "Payback High"]
    for col, text in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col, value=text)
        cell.font = BOLD
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(wrap_text=True)
    for i in range(N_SITES):
        r = 5 + i
        ws.cell(row=r, column=1, value=f"=Sites!A{2 + i}")
        ws.cell(row=r, column=2, value=f"=Sites!C{2 + i}")
        ws.cell(row=r, column=3, value=f"=Sites!D{2 + i}")
        for col in (4, 5, 6):
            ws.cell(row=r, column=col).number_format = "#,##0"
    ws["A26"] = ("NPV in EUR at the discount rate on Inputs. Payback year = first year in which cumulative "
                 "cash turns positive. All inputs are illustrative assumptions.")
    ws["A26"].font = NOTE
    widths = {"A": 7, "B": 26, "C": 28, "D": 12, "E": 12, "F": 12, "G": 13, "H": 13, "I": 13}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    return ws


def main():
    wb = Workbook()
    build_inputs(wb)
    build_sites(wb)
    build_cashflow(wb)
    build_results(wb)
    wb.save(OUT_FILE)
    print(OUT_FILE.relative_to(REPO_ROOT))


if __name__ == "__main__":
    main()
