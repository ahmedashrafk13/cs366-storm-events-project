"""
Builds the Tableau workbook  "Storm_Toll_Dashboards.twbx"  from the cleaned tables.

Structure
---------
  Start Here                      - purpose, stakeholders, how to use, data sources
  D1  Where & When                - Member 1   (V1-V4)
  D2  Hazard Anatomy              - Member 2   (V5-V8)
  D3  The Human Toll              - Member 3   (V9-V12)
  D4  Do Declarations Follow Harm? - shared    (V13-V16)
  D5  How Hazards Compound        - shared     (V17-V19)

Shared parameters: Start Year, End Year, Hazard, Region, ENSO phase, Impact Metric, Map view. Not every control applies to
every view (for example county-year and FEMA tables have no hazard or ENSO key); the Start Here page lists the scope.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from twb_builder import (Col, Dash, DataSource, F, Pane, Param, Sheet, filter_action, gen_lat, gen_lon,
                         highlight_action, package, run, url_action, workbook_xml)

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
OUTDIR = ROOT / "deliverables"
OUTDIR.mkdir(exist_ok=True)
ACTIVE = sys.argv[1] if len(sys.argv) > 1 else "Start Here"
OUTNAME = sys.argv[2] if len(sys.argv) > 2 else "Storm_Toll_Dashboards"

INK, MUTED = "#1f2a37", "#5f6b7a"
HAZ_COLORS = {
    "Tornado": "#CC79A7", "Thunderstorm & Hail": "#0072B2", "Flooding": "#009E73", "Winter & Cold": "#9DD3F2",
    "Heat & Drought": "#D55E00", "Tropical Cyclone": "#E69F00", "Non-Convective Wind": "#882255",
    "Wildfire & Smoke": "#7A4A1E", "Coastal, Surf & Fog": "#F0E442",
}
EF_COLORS = {"EF0": "#fdd9c4", "EF1": "#fcae91", "EF2": "#fb6a4a", "EF3": "#de2d26", "EF4": "#a50f15",
             "EF5": "#4a0109", "EF-Unknown": "#c2a5cf"}
SEX_COLORS = {"Male": "#4e79a7", "Female": "#f28e2b"}
TIER_COLORS = {"1. Under $1": "#fff1e0", "2. $1 - $10": "#fdc58c", "3. $10 - $100": "#f68b3c",
               "4. $100 - $1,000": "#d3441c", "5. Over $1,000": "#7f1d0f"}
CUT_D, CUT_R = (3, 20), (0.2, 0.4)        # rounded from the data terciles ($2.93, $20.44 per resident-year; 20%, 30% of years)
DCL = ["1 <$3", "2 $3-20", "3 >$20"]
RCL = ["1 <20%", "2 20-39%", "3 40%+"]
_BIV = [["#e8e8e8", "#e4acac", "#c85a5a"], ["#b0d5df", "#ad9ea5", "#985356"], ["#64acbe", "#627f8c", "#574249"]]
BIV_COLORS = {f"{DCL[d]} | {RCL[r]}": _BIV[r][d] for d in range(3) for r in range(3)}
GAP_COLORS = {"Declared": "#2a6f97", "No declaration": "#e7c46a", "Gap: high damage, no declaration": "#d1495b"}

# ---------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------
HAZ = list(HAZ_COLORS)
NL = chr(10)
P = {
    "Parameter 1": Param("Parameter 1", "Start Year", "integer", 2016, rng=(2016, 2025, 1), fmt="n0"),
    "Parameter 2": Param("Parameter 2", "End Year", "integer", 2025, rng=(2016, 2025, 1), fmt="n0"),
    "Parameter 3": Param("Parameter 3", "Hazard", "string", "All", members=["All"] + HAZ),
    "Parameter 4": Param("Parameter 4", "Region", "string", "All", members=["All", "Northeast", "Midwest", "South", "West"]),
    "Parameter 5": Param("Parameter 5", "ENSO phase", "string", "All", members=["All", "El Nino", "La Nina", "Neutral"]),
    "Parameter 6": Param("Parameter 6", "Metric", "string", "Damage ($M)",
                         members=["Damage ($M)", "Deaths", "Injuries", "Events"]),
    "Parameter 8": Param("Parameter 8", "Map view", "string", "Highlight the response gap",
                         members=["Highlight the response gap", "All 9 classes"]),
}
PS, PE, PH, PR, PN, PM, PT, PV = (f"[Parameters].[Parameter {i}]" for i in range(1, 9))
_P1, _P2 = PS, PE
PS, PE = f"MIN({_P1}, {_P2})", f"MAX({_P1}, {_P2})"     # Start > End is read as the same range swapped
VS = json.loads((CLEAN / "view_stats.json").read_text()) if (CLEAN / "view_stats.json").exists() else {}
ANN, CAL = VS.get("annotations", {}), VS.get("calendar", {})
NSJ = json.loads((CLEAN / "network_stats.json").read_text())


def read_cols(csv, str_cols=(), date_cols=(), datetime_cols=()):
    df = pd.read_csv(CLEAN / csv, nrows=5000, dtype={c: str for c in str_cols}, low_memory=False)
    cols = []
    for c in df.columns:
        if c in date_cols:
            dt = "date"
        elif c in datetime_cols:
            dt = "datetime"
        elif c in str_cols or not pd.api.types.is_numeric_dtype(df[c]) or pd.api.types.is_bool_dtype(df[c]):
            dt = "string"
        elif pd.api.types.is_integer_dtype(df[c]):
            dt = "integer"
        else:
            dt = "real"
        cols.append(Col(c, dt, role="dimension" if dt in ("string", "date", "datetime") else "measure",
                        type="nominal" if dt == "string" else ("ordinal" if dt in ("date", "datetime") else "quantitative")))
    return cols


def dimify(ds, names, type_="ordinal"):
    for n in names:
        c = ds.cols[n]
        c.role, c.type = "dimension", type_


def fmt(ds, name, f, caption=None):
    ds.cols[name].fmt = f
    if caption:
        ds.cols[name].caption = caption


# ---------------------------------------------------------------------------
# Data source 1: storm events (MAIN) - Tableau copy keeps only the columns the dashboards use
# ---------------------------------------------------------------------------
TAB_COLS = ["Event ID", "Begin Date", "Year", "Month", "Month Name", "Season", "Weekday", "Hour (local)", "Duration Hours",
            "Region", "State", "State Abbr", "Tile X", "Tile Y", "County", "County FIPS", "Zone Type", "NWS Office",
            "Hazard Category", "Event Type", "Magnitude", "Magnitude Unit", "Tornado Rating", "Tornado Length (mi)",
            "Flood Cause", "Report Source", "Latitude", "Longitude", "Deaths Direct", "Deaths Indirect", "Injuries Direct",
            "Injuries Indirect", "Deaths", "Injuries", "Casualties", "Property Damage", "Crop Damage", "Total Damage",
            "Damage Estimated", "Billion-Dollar Event", "ONI", "ENSO Phase", "County Population", "State Population (avg)",
            "County Declared That Year", "Mentions Power Outage", "Mentions Water Rescue", "Mentions Vehicle",
            "Mentions Mobile Home"]
src_csv, tab_csv = CLEAN / "storm_events.csv", CLEAN / "storm_events_tableau.csv"
if not tab_csv.exists() or tab_csv.stat().st_mtime < src_csv.stat().st_mtime:
    _e = pd.read_csv(src_csv, dtype={"County FIPS": str}, low_memory=False)[TAB_COLS]
    for _c in ["Latitude", "Longitude"]:
        _e[_c] = _e[_c].round(3)
    _e.to_csv(tab_csv, index=False)
    print("wrote", tab_csv.name, _e.shape)
ev = DataSource("federated.events", "Storm Events 2016-2025 (NOAA + Census + FEMA + ONI + CPI)", "storm_events_tableau.csv",
                read_cols("storm_events_tableau.csv", str_cols=["County FIPS"], date_cols=["Begin Date"],
                          datetime_cols=["Begin Local", "Begin UTC"]),
                hierarchies={"Geography": ["Region", "State", "County"], "Hazard": ["Hazard Category", "Event Type"]})
dimify(ev, ["Event ID", "Year", "Month", "Hour (local)"])
ev.cols["State"].semantic = "[State].[Name]"
ev.cols["County"].semantic = "[County].[Name]"
ev.cols["Latitude"].semantic = "[Geographical].[Latitude]"
ev.cols["Longitude"].semantic = "[Geographical].[Longitude]"
for c in ["Deaths", "Injuries", "Casualties", "Deaths Direct", "Deaths Indirect", "Injuries Direct", "Injuries Indirect"]:
    fmt(ev, c, "n#,##0")
for c in ["Total Damage", "Property Damage", "Crop Damage"]:
    fmt(ev, c, 'c"$"#,##0')
E = lambda c, d="none", t="nk": F(ev.name, c, d, t)  # noqa

ev.add(
    Col("Tile Col", "string", "dimension", "ordinal", in_csv=False, formula="SPACE(INT([Tile X]))"),
    Col("Tile Row", "string", "dimension", "ordinal", in_csv=False, formula="SPACE(INT(-[Tile Y]))"),
    Col("Global Filter", "boolean", caption="Global Filter (parameters)", in_csv=False,
        formula=f"[Year] >= {PS} AND [Year] <= {PE} AND ({PH} = \"All\" OR [Hazard Category] = {PH}) "
                f"AND ({PR} = \"All\" OR [Region] = {PR}) AND ({PN} = \"All\" OR [ENSO Phase] = {PN})"),
    Col("Events", "integer", "measure", "quantitative", in_csv=False, fmt="n#,##0", formula="COUNT([Event ID])"),
    Col("Week", "string", "dimension", "ordinal", in_csv=False, caption="Week (Jan to Dec)", formula="SPACE(DATEPART('week', [Begin Date]))"),
    Col("Events Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%", caption="Share of events",
        formula="COUNT([Event ID]) / MIN({FIXED : COUNT([Event ID])})"),
    Col("Deaths Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%", caption="Share of deaths",
        formula="SUM([Deaths]) / MIN({FIXED : SUM([Deaths])})"),
    Col("Damage Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%", caption="Share of damage",
        formula="SUM([Total Damage]) / MIN({FIXED : SUM([Total Damage])})"),
    Col("Kills and Costs", "boolean", in_csv=False, caption="Event type has deaths and damage (2016-2025)",
        formula="{FIXED [Event Type]: SUM([Deaths])} > 0 AND {FIXED [Event Type]: SUM([Total Damage])} > 0"),
    Col("Damage ($M)", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", formula="SUM([Total Damage]) / 1000000"),
    Col("Damage ($B)", "real", "measure", "quantitative", in_csv=False, fmt='n"$"#,##0.0"B"', formula="SUM([Total Damage]) / 1000000000"),
    Col("Impact", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Selected Impact Metric",
        formula=f"CASE {PM} WHEN \"Events\" THEN COUNT([Event ID]) WHEN \"Deaths\" THEN SUM([Deaths]) "
                f"WHEN \"Injuries\" THEN SUM([Injuries]) ELSE SUM([Total Damage]) / 1000000 END"),
    Col("Impact Rate", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0.0", caption="Per-capita rate",
        formula=f"CASE {PM} WHEN \"Events\" THEN COUNT([Event ID]) / AVG([State Population (avg)]) * 100000 "
                f"WHEN \"Deaths\" THEN SUM([Deaths]) / AVG([State Population (avg)]) * 1000000 "
                f"WHEN \"Injuries\" THEN SUM([Injuries]) / AVG([State Population (avg)]) * 1000000 "
                f"ELSE SUM([Total Damage]) / AVG([State Population (avg)]) END"),
    Col("Impact Log", "real", "measure", "quantitative", in_csv=False, fmt="n0.0", caption="Selected metric (log10 scale)",
        formula="LOG([Impact] + 1)"),
    Col("Week Tier", "string", "measure", "nominal", in_csv=False, caption="Week severity",
        formula=(f'CASE {PM} '
                 'WHEN "Damage ($M)" THEN (IF [Impact] < 10 THEN "D1 under $10M" ELSEIF [Impact] < 100 THEN "D2 $10M-100M" '
                 'ELSEIF [Impact] < 1000 THEN "D3 $100M-1B" ELSEIF [Impact] < 10000 THEN "D4 $1B-10B" ELSE "D5 over $10B" END) '
                 'WHEN "Deaths" THEN (IF [Impact] < 5 THEN "K1 0-4 deaths" ELSEIF [Impact] < 15 THEN "K2 5-14" '
                 'ELSEIF [Impact] < 30 THEN "K3 15-29" ELSEIF [Impact] < 60 THEN "K4 30-59" ELSE "K5 60+ deaths" END) '
                 'WHEN "Injuries" THEN (IF [Impact] < 10 THEN "I1 0-9 injuries" ELSEIF [Impact] < 30 THEN "I2 10-29" '
                 'ELSEIF [Impact] < 100 THEN "I3 30-99" ELSEIF [Impact] < 300 THEN "I4 100-299" ELSE "I5 300+ injuries" END) '
                 'ELSE (IF [Impact] < 600 THEN "E1 under 600 events" ELSEIF [Impact] < 1000 THEN "E2 600-999" '
                 'ELSEIF [Impact] < 1500 THEN "E3 1,000-1,499" ELSEIF [Impact] < 2500 THEN "E4 1,500-2,499" ELSE "E5 2,500+ events" END) END')),
    Col("Seasonal Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%", caption="Share of the year's total",
        formula="ZN([Impact]) / WINDOW_SUM(ZN([Impact]))", table_calc="Columns"),
    Col("Rate Label", "string", "measure", "nominal", in_csv=False, caption="Per-capita rate (label)",
        formula=f"STR(ROUND([Impact Rate], 1)) + CASE {PM} WHEN \"Events\" THEN \" events per 100k residents\" "
                f"WHEN \"Deaths\" THEN \" deaths per million residents\" "
                f"WHEN \"Injuries\" THEN \" injuries per million residents\" ELSE \" dollars of damage per resident\" END"),
    Col("Damage per Event", "real", "measure", "quantitative", in_csv=False, fmt='c"$"#,##0',
        formula="SUM([Total Damage]) / COUNT([Event ID])"),
    Col("Hour Share", "real", "measure", "quantitative", in_csv=False, fmt="p0.0%", caption="Share of category's events",
        formula="COUNT([Event ID]) / WINDOW_SUM(COUNT([Event ID]))", table_calc="Columns"),
    Col("Billion-Dollar Events", "integer", "measure", "quantitative", in_csv=False, fmt="n#,##0",
        formula="SUM([Billion-Dollar Event])"),
    Col("Rescue Mentions", "integer", "measure", "quantitative", in_csv=False, fmt="n#,##0", formula="SUM([Mentions Water Rescue])"),
    Col("Power Outage Mentions", "integer", "measure", "quantitative", in_csv=False, fmt="n#,##0", formula="SUM([Mentions Power Outage])"),
)
_TIER5 = ["#fee5d9", "#fcae91", "#fb6a4a", "#de2d26", "#a50f15"]
_WT = {"D": ["D1 under $10M", "D2 $10M-100M", "D3 $100M-1B", "D4 $1B-10B", "D5 over $10B"],
       "K": ["K1 0-4 deaths", "K2 5-14", "K3 15-29", "K4 30-59", "K5 60+ deaths"],
       "I": ["I1 0-9 injuries", "I2 10-29", "I3 30-99", "I4 100-299", "I5 300+ injuries"],
       "E": ["E1 under 600 events", "E2 600-999", "E3 1,000-1,499", "E4 1,500-2,499", "E5 2,500+ events"]}
ev.palettes = [(E("Week Tier", "usr", "nk").inst, {lab: _TIER5[i] for labs in _WT.values() for i, lab in enumerate(labs)}),
               (E("Hazard Category").inst, HAZ_COLORS),
               ("[:Measure Names]", {f"[{ev.name}].[usr:Events Share:qk]": "#2a6f97", f"[{ev.name}].[usr:Deaths Share:qk]": "#b3262d",
                                     f"[{ev.name}].[usr:Damage Share:qk]": "#E69F00"})]

# ---------------------------------------------------------------------------
# Data source 2: fatalities
# ---------------------------------------------------------------------------
fa = DataSource("federated.fatal", "Storm Fatalities 2016-2025 (NOAA, person level)", "storm_fatalities.csv",
                read_cols("storm_fatalities.csv"), hierarchies={"Hazard": ["Hazard Category", "Event Type"]})
dimify(fa, ["Fatality ID", "Event ID", "Year", "Month"])
fa.cols["State"].semantic = "[State].[Name]"
A = lambda c, d="none", t="nk": F(fa.name, c, d, t)  # noqa
fa.add(
    Col("Global Filter", "boolean", in_csv=False,
        formula=f"[Year] >= {PS} AND [Year] <= {PE} AND ({PH} = \"All\" OR [Hazard Category] = {PH}) "
                f"AND ({PR} = \"All\" OR [Region] = {PR}) AND ({PN} = \"All\" OR [ENSO Phase] = {PN})"),
    Col("Window Filter", "boolean", in_csv=False, caption="Hazard, region and ENSO only (V11 keeps its fixed windows)",
        formula=f"({PH} = \"All\" OR [Hazard Category] = {PH}) AND ({PR} = \"All\" OR [Region] = {PR}) "
                f"AND ({PN} = \"All\" OR [ENSO Phase] = {PN})"),
    Col("Fatalities", "integer", "measure", "quantitative", in_csv=False, fmt="n#,##0", formula="COUNT([Fatality ID])"),
    Col("Period", "string", in_csv=False, formula="IF [Year] <= 2020 THEN \"2016-2020\" ELSE \"2021-2025\" END"),
    # fixed five-year windows: the denominator is always 5 calendar years, so a year with no deaths still counts
    Col("Deaths per Year", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Average deaths per year",
        formula="COUNT([Fatality ID]) / 5"),
    Col("Deaths per Year (dot)", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Average deaths per year ",
        formula="COUNT([Fatality ID]) / 5"),
    Col("Early Rate", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0",
        formula="{FIXED [Hazard Category]: SUM(IF [Year] <= 2020 THEN 1 ELSE 0 END)} / 5"),
    Col("Late Rate", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0",
        formula="{FIXED [Hazard Category]: SUM(IF [Year] > 2020 THEN 1 ELSE 0 END)} / 5"),
    Col("Change Label", "string", "measure", "nominal", in_csv=False, caption="Change",
        formula=('IF MIN([Period]) = "2021-2025" THEN STR(INT(ROUND(MIN([Late Rate]), 0))) + "/yr (" + '
                 '(IF MIN([Early Rate]) = 0 THEN "none in 2016-20" ELSE '
                 '(IF MIN([Late Rate]) >= MIN([Early Rate]) THEN "+" ELSE "" END) + '
                 'STR(INT(ROUND((MIN([Late Rate]) / MIN([Early Rate]) - 1) * 100, 0))) + "%" END) + ")" END')),
    Col("Pyramid Count", "integer", "measure", "quantitative", in_csv=False, fmt="*#,##0;#,##0",
        caption="Fatalities (males left, females right)", formula="SUM(IF [Sex] = \"Male\" THEN -1 ELSE 1 END)"),
    Col("Deaths per Million", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0.0",
        caption="Deaths per million residents", formula="COUNT([Fatality ID]) / AVG([State Population (avg)]) * 1000000"),
    Col("Vehicle Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        formula="SUM(IF [Location Group] = \"In a vehicle\" THEN 1 ELSE 0 END) / COUNT([Fatality ID])"),
    Col("Indirect Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        formula="SUM(IF [Fatality Type] = \"Indirect\" THEN 1 ELSE 0 END) / COUNT([Fatality ID])"),
    Col("Median Age", "real", "measure", "quantitative", in_csv=False, fmt="n0", formula="MEDIAN([Age])"),
    Col("Over 65 Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        formula="SUM(IF [Age] >= 65 THEN 1 ELSE 0 END) / SUM(IF NOT ISNULL([Age]) THEN 1 ELSE 0 END)"),
)
fa.palettes = [(A("Hazard Category").inst, HAZ_COLORS), (A("Sex").inst, SEX_COLORS),
               (A("Period").inst, {"2016-2020": "#4a90c2", "2021-2025": "#b3262d"})]

# ---------------------------------------------------------------------------
# Data source 3: county x year panel (damage vs FEMA declarations)
# ---------------------------------------------------------------------------
cy = DataSource("federated.county", "County-Year Panel (NOAA damage + Census + FEMA declarations)", "county_year_panel.csv",
                read_cols("county_year_panel.csv", str_cols=["County FIPS"]), hierarchies={"Geography": ["Region", "State", "County"]})
dimify(cy, ["Year"])
cy.cols["State"].semantic = "[State].[Name]"
cy.cols["County"].semantic = "[County].[Name]"
fmt(cy, "Total Damage", 'c"$"#,##0')
fmt(cy, "Population", "n#,##0")
C = lambda c, d="none", t="nk": F(cy.name, c, d, t)  # noqa
cy.add(
    Col("Global Filter", "boolean", in_csv=False,
        formula=f"[Year] >= {PS} AND [Year] <= {PE} AND ({PR} = \"All\" OR [Region] = {PR})"),
    Col("Damage per Resident", "real", "measure", "quantitative", in_csv=False, fmt='c"$"#,##0.00',
        formula="SUM([Total Damage]) / AVG([Population])"),
    Col("Has Damage", "boolean", in_csv=False, caption="County has any damage (2016-2025)",
        formula="{FIXED [County FIPS]: SUM([Total Damage])} > 0"),
    Col("Declarations", "integer", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Federal declarations",
        formula="SUM([Federal Declarations])"),
    Col("Declared County-Years", "integer", "measure", "quantitative", in_csv=False, fmt="n#,##0",
        formula="SUM(IF [Federal Declarations] > 0 THEN 1 ELSE 0 END)"),
    Col("Covered Damage Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        caption="Share of damage in declared county-years",
        formula="SUM(IF [Federal Declarations] > 0 THEN [Total Damage] ELSE 0 END) / SUM([Total Damage])"),
    Col("Damage Tier", "string", "measure", "nominal", in_csv=False, caption="Damage per resident (tier)",
        formula="IF [Damage per Resident] < 1 THEN \"1. Under $1\" ELSEIF [Damage per Resident] < 10 THEN \"2. $1 - $10\" "
                "ELSEIF [Damage per Resident] < 100 THEN \"3. $10 - $100\" ELSEIF [Damage per Resident] < 1000 THEN "
                "\"4. $100 - $1,000\" ELSE \"5. Over $1,000\" END"),
    Col("Gap Status", "string", "measure", "nominal", in_csv=False, caption="Response status",
        formula="IF SUM([Federal Declarations]) > 0 THEN \"Declared\" ELSEIF [Damage per Resident] >= 100 THEN "
                "\"Gap: high damage, no declaration\" ELSE \"No declaration\" END"),
    Col("Gap Damage per Resident", "real", "measure", "quantitative", in_csv=False, fmt='c"$"#,##0',
        caption="Damage per resident (counties with no declaration)",
        formula="IF SUM([Federal Declarations]) = 0 THEN [Damage per Resident] END"),
    Col("Damage ($M)", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", formula="SUM([Total Damage]) / 1000000"),
    Col("Damage ($B)", "real", "measure", "quantitative", in_csv=False, fmt='n"$"#,##0.0"B"', formula="SUM([Total Damage]) / 1000000000"),
    Col("Undeclared Damage ($M)", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0.0",
        caption="Damage in county-years with no declaration ($M, 2025)",
        formula="SUM(IF [Federal Declarations] = 0 THEN [Total Damage] ELSE 0 END) / 1000000"),
    Col("Uncovered Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        caption="Share of damage in years with no federal declaration",
        formula="SUM(IF [Federal Declarations] = 0 THEN [Total Damage] ELSE 0 END) / SUM([Total Damage])"),
    Col("County Annual DPR", "real", "measure", "quantitative", in_csv=False, fmt='c"$"#,##0.00', caption="Damage per resident per year",
        formula="{FIXED [County FIPS]: SUM([Total Damage]) / AVG([Population]) / COUNTD([Year])}"),
    Col("County Declared Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%", caption="Share of years with a declaration",
        formula="{FIXED [County FIPS]: SUM(IF [Federal Declarations] > 0 THEN 1 ELSE 0 END) / COUNTD([Year])}"),
    Col("Damage Class", "string", in_csv=False, caption="Damage per resident per year",
        formula=f'IF [County Annual DPR] < {CUT_D[0]} THEN "{DCL[0]}" ELSEIF [County Annual DPR] < {CUT_D[1]} THEN "{DCL[1]}" ELSE "{DCL[2]}" END'),
    Col("Response Class", "string", in_csv=False, caption="Years with a federal declaration",
        formula=f'IF [County Declared Share] < {CUT_R[0]} THEN "{RCL[0]}" ELSEIF [County Declared Share] < {CUT_R[1]} THEN "{RCL[1]}" ELSE "{RCL[2]}" END'),
    Col("Bivariate Class", "string", in_csv=False, caption="Damage x response class", formula='[Damage Class] + " | " + [Response Class]'),
    Col("Map Class", "string", in_csv=False, caption="Map colour",
        formula=(f'IF {PV} = "All 9 classes" THEN [Bivariate Class] '
                 f'ELSEIF [Damage Class] = "{DCL[2]}" AND [Response Class] = "{RCL[0]}" THEN "Hurt, rarely declared" '
                 f'ELSEIF [Damage Class] = "{DCL[2]}" THEN "Hurt, declared" ELSE "Other counties" END')),
)

# ---------------------------------------------------------------------------
# Data source 4: tornado tracks
# ---------------------------------------------------------------------------
tr = DataSource("federated.tracks", "Tornado Tracks 2016-2025 (NOAA begin/end points)", "tornado_tracks.csv",
                read_cols("tornado_tracks.csv", date_cols=["Begin Date"]))
dimify(tr, ["Event ID", "Year", "Month", "Point", "Hour (local)"])
tr.cols["Latitude"].semantic = "[Geographical].[Latitude]"
tr.cols["Longitude"].semantic = "[Geographical].[Longitude]"
fmt(tr, "Total Damage", 'c"$"#,##0')
T = lambda c, d="none", t="nk": F(tr.name, c, d, t)  # noqa
tr.add(Col("Global Filter", "boolean", in_csv=False,
           formula=f"[Year] >= {PS} AND [Year] <= {PE} AND ({PR} = \"All\" OR [Region] = {PR}) "
                   f"AND ({PN} = \"All\" OR [ENSO Phase] = {PN})"))
tr.add(Col("Time of Day", "string", in_csv=False, caption="Night or day",
           formula="IF [Hour (local)] >= 20 OR [Hour (local)] < 6 THEN \"Night\" ELSE \"Day\" END"))
tr.palettes = [(T("Tornado Rating").inst, EF_COLORS), (T("Time of Day").inst, {"Night": "#1F2A37", "Day": "#F3C98B"})]
ev.palettes.append((E("Tornado Rating", "none", "ok").inst, EF_COLORS))
cy.palettes = [(C("Damage Tier", "usr", "nk").inst, TIER_COLORS), (C("Gap Status", "usr", "nk").inst, GAP_COLORS),
               (C("Bivariate Class").inst, BIV_COLORS),
               (C("Map Class").inst, {**BIV_COLORS, "Hurt, rarely declared": "#c0392b", "Hurt, declared": "#4f86b8",
                                      "Other counties": "#f3efe6"})]

# ---------------------------------------------------------------------------
# Data source 5: FEMA declarations (one row per weather declaration)
# ---------------------------------------------------------------------------
fm = DataSource("federated.fema", "FEMA Weather Declarations 2016-2025 (OpenFEMA)", "fema_declarations.csv",
                read_cols("fema_declarations.csv", date_cols=["Begin Date"]))
dimify(fm, ["Disaster Number", "Year"])
M_ = lambda c, d="none", t="nk": F(fm.name, c, d, t)  # noqa
fm.add(Col("Global Filter", "boolean", in_csv=False,
           formula=f'[Year] >= {PS} AND [Year] <= {PE} AND ({PR} = "All" OR [Region] = {PR})'))
fm.palettes = [(M_("Declaration Type").inst, {"Emergency": "#E69F00", "Major disaster": "#2a6f97"})]

# ---------------------------------------------------------------------------
# Expert-view data sources (pipeline/01c_expert_tables.py), added 12 Dec 2026
# ---------------------------------------------------------------------------
REGION_COLORS = {"Northeast": "#332288", "Midwest": "#44AA99", "South": "#CC6677", "West": "#AA4499"}
DIEL = ["under 0.33x", "0.33-0.5x", "0.5-0.8x", "0.8-1.25x (even)", "1.25-2x", "2-3x", "over 3x"]
DIEL_COLORS = dict(zip(DIEL, ["#2166ac", "#67a9cf", "#bcd9ea", "#f7f1e3", "#f6c3a6", "#e3795a", "#b2182b"]))
LIFT = ["4x or more", "2-4x", "1.25-2x", "0.8-1.25x (independent)", "0.5-0.8x", "under 0.5x", "1-4 shared (too few to judge)",
        "Same type (diagonal)", "Never in one episode"]
LIFT_COLORS = dict(zip(LIFT, ["#b2182b", "#e3795a", "#f6c3a6", "#f7f1e3", "#92c5de", "#2166ac", "#e9dcf2", "#1f2a37", "#ffffff"]))
CPLX_COLORS = {"1 type": "#c6dbef", "2 types": "#6baed6", "3 types": "#2171b5", "4+ types": "#08306b"}
GF_STD = (f"[Year] >= {PS} AND [Year] <= {PE} AND ({PR} = \"All\" OR [Region] = {PR}) "
          f"AND ({PN} = \"All\" OR [ENSO Phase] = {PN})")

# V7 radial clock
ck = DataSource("federated.clock", "Hour-of-day clock (NOAA events, hazard x local hour, polygons)", "hour_clock.csv",
                read_cols("hour_clock.csv", str_cols=["Hazard Category", "Label", "Label ID", "Hour Label", "Kind"]))
dimify(ck, ["Hour (local)", "Year", "Ring", "Vertex"])
K = lambda c, d="none", t="nk": F(ck.name, c, d, t)  # noqa
ck.add(
    Col("Global Filter", "boolean", in_csv=False,
        formula=f'[Kind] <> "cell" OR ({GF_STD} AND ({PH} = "All" OR [Hazard Category] = {PH}))'),
    Col("Hazard Total", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0",
        formula="{FIXED [Hazard Category], [Vertex]: SUM([Events])}"),
    Col("Hour Share", "real", "measure", "quantitative", in_csv=False, fmt="p0.0%", caption="Share of the hazard's events",
        formula="SUM([Events]) / MIN([Hazard Total])"),
    Col("Diel Index", "real", "measure", "quantitative", in_csv=False, fmt="n0.00", caption="Times an even (1/24) share",
        formula="SUM([Events]) / MIN([Hazard Total]) * 24"),
    Col("Diel Class", "string", "measure", "nominal", in_csv=False, caption="Hour vs. an even clock",
        formula=(f'IF [Diel Index] < 0.33 THEN "{DIEL[0]}" ELSEIF [Diel Index] < 0.5 THEN "{DIEL[1]}" '
                 f'ELSEIF [Diel Index] < 0.8 THEN "{DIEL[2]}" ELSEIF [Diel Index] <= 1.25 THEN "{DIEL[3]}" '
                 f'ELSEIF [Diel Index] <= 2 THEN "{DIEL[4]}" ELSEIF [Diel Index] <= 3 THEN "{DIEL[5]}" ELSE "{DIEL[6]}" END')),
    Col("Y Cell", "real", "measure", "quantitative", in_csv=False, formula='IF [Kind] = "cell" THEN [Y] ELSE 99 END'),
    Col("Y Label", "real", "measure", "quantitative", in_csv=False, formula='IF [Kind] <> "cell" THEN [Y] ELSE 99 END'),
)
ck.palettes = [(K("Diel Class", "usr", "nk").inst, DIEL_COLORS)]

# V12 parallel coordinates
sp = DataSource("federated.profiles", "State impact profiles (6 per-capita axes, long format)", "state_profiles.csv",
                read_cols("state_profiles.csv"))
dimify(sp, ["Year", "Axis"])
S_ = lambda c, d="none", t="nk": F(sp.name, c, d, t)  # noqa
YRS = f"({PE} - {PS} + 1)"
sp.add(
    Col("Global Filter", "boolean", in_csv=False, formula=f'{GF_STD} AND ({PH} = "All" OR [Hazard Category] = {PH})'),
    Col("Axis Pos", "real", "measure", "quantitative", in_csv=False, caption="Axis", formula="[Axis]"),
    Col("State Rate", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0.0", caption="Value on this axis",
        formula=("{FIXED [State], [Axis]: CASE MIN([Axis]) "
                 f"WHEN 1 THEN SUM([Events]) / AVG([Population]) * 100000 / {YRS} "
                 f"WHEN 2 THEN SUM([Damage]) / AVG([Population]) / {YRS} "
                 "WHEN 3 THEN SUM([Damage]) / SUM([Events]) / 1000 "
                 "WHEN 4 THEN SUM([Deaths]) / SUM([Events]) * 1000 "
                 f"WHEN 5 THEN SUM([Deaths]) / AVG([Population]) * 1000000 / {YRS} "
                 f"ELSE SUM([Injuries]) / AVG([Population]) * 1000000 / {YRS} END}}")),
    Col("Log Rate", "real", "measure", "quantitative", in_csv=False, formula="LOG([State Rate] + 1)"),
    Col("Axis Lo", "real", "measure", "quantitative", in_csv=False, formula="{FIXED [Axis]: MIN([Log Rate])}"),
    Col("Axis Hi", "real", "measure", "quantitative", in_csv=False, formula="{FIXED [Axis]: MAX([Log Rate])}"),
    Col("Scaled", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        caption="Position on axis (log, lowest to highest state)",
        formula="IF [Axis Hi] = [Axis Lo] THEN 0.5 ELSE ([Log Rate] - [Axis Lo]) / ([Axis Hi] - [Axis Lo]) END"),
    Col("End Label", "string", "measure", "nominal", in_csv=False, caption="State (line end)",
        formula="IF MIN([Axis]) = 6 AND (AVG([Scaled]) >= 0.85 OR AVG([Scaled]) <= 0.12) THEN MIN([State Abbr]) END"),
)
sp.palettes = [(S_("Region").inst, REGION_COLORS)]

# V10 parallel sets
ps = DataSource("federated.sets", "Fatality parallel sets (pre-computed ribbons, 50 control settings)", "fatality_sets.csv",
                read_cols("fatality_sets.csv", str_cols=["Hazard Category", "To", "Label", "Label Side"]))
dimify(ps, ["Vertex"])
Q = lambda c, d="none", t="nk": F(ps.name, c, d, t)  # noqa
ps.add(
    Col("Global Filter", "boolean", in_csv=False, formula=f"[Hazard Sel] = {PH} AND [Region Sel] = {PR}"),
    Col("Y Poly", "real", "measure", "quantitative", in_csv=False, formula='IF [Kind] <> "label" THEN [Y] ELSE 99 END'),
    Col("Y Lab", "real", "measure", "quantitative", in_csv=False, formula='IF [Kind] = "label" THEN [Y] ELSE 99 END'),
)
fmt(ps, "Deaths", "n#,##0")
fmt(ps, "Share", "p0.0%")
ps.palettes = [(Q("Colour Key").inst, {**HAZ_COLORS, "Axis bar": "#3b4652"})]

# V17 adjacency matrix
mx = DataSource("federated.matrix", "Hazard co-occurrence matrix (event types sharing a NOAA episode)", "hazard_matrix.csv",
                read_cols("hazard_matrix.csv"))
dimify(mx, ["Year", "Order A", "Order B"])
X_ = lambda c, d="none", t="nk": F(mx.name, c, d, t)  # noqa
mx.add(
    Col("Global Filter", "boolean", in_csv=False, formula=f"[Scaffold] = 1 OR ({GF_STD})"),
    Col("Hazard Rows", "boolean", in_csv=False, caption="Rows in the chosen hazard",
        formula=f'{PH} = "All" OR [Category A] = {PH}'),
    Col("Col Key", "string", "dimension", "ordinal", in_csv=False, caption="Event type (column)",
        formula="SPACE(INT([Order B]))"),
    Col("nA", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Episodes with the row type",
        formula="{FIXED [Type A]: SUM(IF [Diagonal] = 1 THEN [Episodes] END)}"),
    Col("nB", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Episodes with the column type",
        formula="{FIXED [Type B]: SUM(IF [Diagonal] = 1 THEN [Episodes] END)}"),
    Col("NE", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="All episodes",
        formula="{FIXED : SUM([Episode Weight])}"),
    Col("Pair Episodes", "integer", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Episodes with both types",
        formula="SUM([Episodes])"),
    Col("Lift", "real", "measure", "quantitative", in_csv=False, fmt="n0.00",
        caption="Lift (observed / expected if independent)",
        formula="SUM([Episodes]) * MIN([NE]) / (MIN([nA]) * MIN([nB]))"),
    Col("Cond Prob", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        caption="Share of row-type episodes that also had the column type", formula="SUM([Episodes]) / MIN([nA])"),
    Col("Lift Class", "string", "measure", "nominal", in_csv=False, caption="Co-occurrence vs. chance",
        formula=(f'IF MIN([Diagonal]) = 1 THEN "{LIFT[7]}" ELSEIF SUM([Episodes]) = 0 THEN "{LIFT[8]}" '
                 f'ELSEIF SUM([Episodes]) < 5 THEN "{LIFT[6]}" '
                 f'ELSEIF [Lift] >= 4 THEN "{LIFT[0]}" ELSEIF [Lift] >= 2 THEN "{LIFT[1]}" '
                 f'ELSEIF [Lift] >= 1.25 THEN "{LIFT[2]}" ELSEIF [Lift] > 0.8 THEN "{LIFT[3]}" '
                 f'ELSEIF [Lift] > 0.5 THEN "{LIFT[4]}" ELSE "{LIFT[5]}" END')),
)
mx.palettes = [(X_("Lift Class", "usr", "nk").inst, LIFT_COLORS)]

# V18 node-link
nw = DataSource("federated.network", "Hazard co-occurrence network (fixed-seed force-directed layout)", "hazard_network.csv",
                read_cols("hazard_network.csv"))
dimify(nw, ["Year", "End"])
N_ = lambda c, d="none", t="nk": F(nw.name, c, d, t)  # noqa
nw.add(
    Col("Global Filter", "boolean", in_csv=False, formula=GF_STD),
    Col("Hazard Links", "boolean", in_csv=False, caption="Touches the chosen hazard",
        formula=f'[Kind] = "node" OR {PH} = "All" OR [Category A] = {PH} OR [Category B] = {PH}'),
    Col("Y Edge", "real", "measure", "quantitative", in_csv=False, formula='IF [Kind] = "edge" THEN [Y] ELSE 99 END'),
    Col("Y Node", "real", "measure", "quantitative", in_csv=False, formula='IF [Kind] = "node" THEN [Y] ELSE 99 END'),
    Col("Link Episodes", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Episodes with both types",
        formula='SUM(IF [Kind] = "edge" THEN [Episodes] END) / 2'),
    Col("Node Episodes", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Episodes with this type",
        formula='SUM(IF [Kind] = "node" THEN [Episodes] END)'),
)
fmt(nw, "Decade Lift", "n0.0")
nw.palettes = [(N_("Category A").inst, HAZ_COLORS)]

# V19 share-flow bars + D5 KPIs
mk = DataSource("federated.shares", "Storm episodes by complexity (number of distinct event types), share-flow geometry",
                "episode_shares.csv", read_cols("episode_shares.csv"))
dimify(mk, ["Year", "Complexity", "Corner", "M"])
B_ = lambda c, d="none", t="nk": F(mk.name, c, d, t)  # noqa
SHARE_MEAS = ["Episodes", "Deaths", "Injuries", "Damage"]
mk.add(*[Col(f"S{m}{k}", "real", "measure", "quantitative", in_csv=False,
             formula=f"{{FIXED : SUM(IF [Complexity] = {k} THEN [{v}] END)}} / {{FIXED : SUM([{v}])}}")
         for m, v in enumerate(SHARE_MEAS) for k in (1, 2, 3, 4)])
SHARE_F = "CASE [M] " + " ".join(
    f"WHEN {m} THEN (CASE [Complexity] WHEN 1 THEN [S{m}1] WHEN 2 THEN [S{m}2] WHEN 3 THEN [S{m}3] ELSE [S{m}4] END)"
    for m in range(4)) + " END"
CUM_F = "CASE [M] " + " ".join(
    f"WHEN {m} THEN (CASE [Complexity] WHEN 1 THEN 0 WHEN 2 THEN [S{m}1] WHEN 3 THEN [S{m}1] + [S{m}2] "
    f"ELSE [S{m}1] + [S{m}2] + [S{m}3] END)" for m in range(4)) + " END"
mk.add(
    Col("Global Filter", "boolean", in_csv=False, formula=f'{GF_STD} AND ({PH} = "All" OR [Main Hazard] = {PH})'),
    Col("Eps1", "real", "measure", "quantitative", in_csv=False, formula="IF [Primary] = 1 THEN [Episodes] END"),
    Col("Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%", caption="Share of the column total", formula=SHARE_F),
    Col("Cum Below", "real", "measure", "quantitative", in_csv=False, formula=CUM_F),
    Col("Y Poly", "real", "measure", "quantitative", in_csv=False,
        formula='IF [Kind] = "label" THEN 99 ELSE [Cum Below] + [Top] * [Share] END'),
    Col("Y Lab", "real", "measure", "quantitative", in_csv=False,
        formula='IF [Kind] = "label" THEN [Cum Below] + 0.5 * [Share] ELSE 99 END'),
    Col("Share Label", "string", "measure", "nominal", in_csv=False, caption="Share",
        formula='IF MIN([Kind]) = "label" AND MIN([Share]) >= 0.035 THEN STR(INT(ROUND(MIN([Share]) * 100, 0))) + "%" END'),
    Col("Column Name", "string", in_csv=False, caption="Column",
        formula='CASE [M] WHEN 0 THEN "episodes" WHEN 1 THEN "deaths" WHEN 2 THEN "injuries" ELSE "damage" END'),
    Col("Label Ink", "string", in_csv=False, formula='IF [Complexity] >= 3 THEN "light" ELSE "dark" END'),
    Col("Episodes Total", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", formula="SUM([Eps1])"),
    Col("Compound Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        formula="SUM(IF [Complexity] > 1 THEN [Eps1] END) / SUM([Eps1])"),
    Col("Compound Deaths", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        formula="SUM(IF [Primary] = 1 AND [Complexity] > 1 THEN [Deaths] END) / SUM(IF [Primary] = 1 THEN [Deaths] END)"),
    Col("Compound Damage", "real", "measure", "quantitative", in_csv=False, fmt="p0%",
        formula="SUM(IF [Primary] = 1 AND [Complexity] >= 4 THEN [Damage] END) / SUM(IF [Primary] = 1 THEN [Damage] END)"),
)
FLOW_COLORS = {"1 type (flow)": "#e6eef7", "2 types (flow)": "#c3dbee", "3 types (flow)": "#9cbedf", "4+ types (flow)": "#8aa0c2"}
mk.palettes = [(B_("Fill Key").inst, {**CPLX_COLORS, **FLOW_COLORS}), (B_("Label Ink").inst, {"dark": "#1f2a37", "light": "#ffffff"})]

ALL_FILTER_PARAMS = ["Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5"]


def tip(*items):
    """tooltip runs helper: strings -> label text, (label, F) -> label + bold value, ('#', F) -> heading field."""
    out = []
    for it in items:
        if isinstance(it, str):
            out.append((it, None, False))
        elif it[0] == "#":
            out.append(("", it[1], True))
        else:
            out.append((it[0], it[1], False))
    return out


sheets: list[Sheet] = []


def add(sh: Sheet):
    sheets.append(sh)
    return sh


AGGF = {"sum": "SUM", "avg": "AVG", "max": "MAX"}


def kpi(name, ds, field_, label, color=INK, filt=None):
    """KPI tile: a captioned copy of the measure shown with Measure Names / Multiple Values (big number + label)."""
    src = ds.cols[field_.col]
    formula = src.formula if src.formula else f"{AGGF[field_.d]}([{field_.col}])"
    cname = "KPI " + name
    ds.add(Col(cname, "real" if src.datatype in ("string", "boolean") else src.datatype, "measure", "quantitative",
               caption=label, formula=formula, fmt=src.fmt, in_csv=False))
    return add(Sheet(name, ds, bool_filters=[filt], kpi=F(ds.name, cname, "usr", "qk"), kpi_color=color))


# ===========================================================================
# D1  WHERE & WHEN  (Member 1)
# ===========================================================================
GF_E = E("Global Filter")
IMP, RATE = E("Impact", "usr", "qk"), E("Impact Rate", "usr", "qk")
EVT, DTH, INJ = E("Events", "usr", "qk"), E("Deaths", "sum", "qk"), E("Injuries", "sum", "qk")
DMG_B, DMG_M = E("Damage ($B)", "usr", "qk"), E("Damage ($M)", "usr", "qk")

kpi("KPI Events", ev, EVT, "Storm events recorded", filt=GF_E)
kpi("KPI Deaths", ev, DTH, "Deaths (direct + indirect)", color="#b3262d", filt=GF_E)
kpi("KPI Injuries", ev, INJ, "Injuries", filt=GF_E)
kpi("KPI Damage", ev, DMG_B, "Damage, 2025 dollars", color="#b3262d", filt=GF_E)
kpi("KPI Billion", ev, E("Billion-Dollar Events", "usr", "qk"), "Single events >= $1B", filt=GF_E)

TCOL, TROW = E("Tile Col", "none", "ok"), E("Tile Row", "none", "ok")
add(Sheet("V1 State Impact Map", ev, rows=TROW.full, cols=TCOL.full,
          title="V1  Where is the burden heaviest?",
          subtitle="Tile-grid map, one equal square per state, coloured by {P:Parameter 6} per resident. Click a state to filter.",
          bool_filters=[GF_E], palette_rules=[(RATE, "red_10_0", "interpolated", None, False)],
          hide_headers=[(TCOL.full, "cols"), (TROW.full, "rows")], no_grid=True,
          panes=[Pane(mark="Square", color=RATE, lod=[E("State")], text=[E("State Abbr")], labels=True,
                      label_runs=[("", E("State Abbr"), True, 9, "#1f2a37")],
                      tooltip=[IMP, EVT, DTH, DMG_B, E("Rate Label", "usr", "nk")],
                      tooltip_runs=tip(("#", E("State")), (NL + "Rate: ", E("Rate Label", "usr", "nk")),
                                       (NL + "Selected metric total: ", IMP), (NL + "Events: ", EVT), (NL + "Deaths: ", DTH),
                                       (NL + "Damage ($B, 2025): ", DMG_B), NL + "Click to filter the page"))]))

WK, ILOG, SSH = E("Week", "none", "ok"), E("Impact Log", "usr", "qk"), E("Seasonal Share", "usr", "qk")
WT = E("Week Tier", "usr", "nk")
add(Sheet("V2 Decade Calendar", ev, rows=E("Year", "none", "ok").full, cols=WK.full,
          title="V2  A decade, week by week",
          subtitle="Each row = a year, each cell = a week (Jan to Dec). Darker = worse week by {P:Parameter 6}.",
          bool_filters=[GF_E], no_grid=True, hide_headers=[(WK.full, "cols")],
          panes=[Pane(mark="Square", color=WT, mark_size=3.5, tooltip=[IMP, EVT, DTH, DMG_B, E("Begin Date", "min", "qk"), WT],
                      tooltip_runs=tip(("Week of ", None), ("", E("Begin Date", "min", "qk")), (NL + "Severity: ", WT),
                                       (NL + "Selected metric: ", IMP), (NL + "Events: ", EVT), (NL + "Deaths: ", DTH),
                                       (NL + "Damage ($B): ", DMG_B)))]))

add(Sheet("V3 Seasonal Profiles", ev, rows=f"({E('Hazard Category').full} / {SSH.full})", cols=E("Month Name").full,
          title="V3  Each hazard's seasonal fingerprint",
          subtitle="Small multiples: share of each hazard's {P:Parameter 6} falling in each month (each row sums to 100%).",
          bool_filters=[GF_E], sorts=[(E("Month Name"), E("Month", "min", "qk"), "ASC", "columns")],
          header_widths=[(E("Hazard Category").full, 150)], hide_axes=[(SSH.full, "rows")],
          panes=[Pane(mark="Area", color=E("Hazard Category"), opacity=0.85, tooltip=[IMP, EVT],
                      tooltip_runs=tip(("#", E("Hazard Category")), (" in ", E("Month Name")),
                                       (NL + "Share of the year's total: ", SSH), (NL + "Selected metric: ", IMP),
                                       (NL + "Events: ", EVT)))]))

ES, DS_, GS = E("Events Share", "usr", "qk"), E("Deaths Share", "usr", "qk"), E("Damage Share", "usr", "qk")
add(Sheet("V4 Share Dot Plot", ev, rows=E("Hazard Category").full, cols=f"[{ev.name}].[Multiple Values]",
          title="V4  What happens most is not what kills or costs most",
          subtitle="Cleveland dot plot: share of all events (blue), deaths (red) and damage (orange). Click a hazard to filter the page.",
          bool_filters=[GF_E], context=True, measure_values=[ES, DS_, GS],
          sorts=[(E("Hazard Category"), DS_, "DESC", "rows")], header_widths=[(E("Hazard Category").full, 150)],
          header_font=8, hide_field_labels=True,
          styles=(f'<style-rule element="axis"><format attr="title" class="0" field="[{ev.name}].[Multiple Values]" scope="cols" '
                  f'value="Share of the decade total (events, deaths, damage)" />'
                  f'<format attr="text-format" class="0" field="[{ev.name}].[Multiple Values]" scope="cols" value="p0%" /></style-rule>'),
          panes=[Pane(mark="Circle", color=f"[{ev.name}].[:Measure Names]", mark_size=1.6, text=[f"[{ev.name}].[Multiple Values]"], labels=True,
                      tooltip=[ES, DS_, GS, EVT, DTH, DMG_B],
                      tooltip_runs=tip(("#", E("Hazard Category")), (NL + "Share of events: ", ES), (NL + "Share of deaths: ", DS_),
                                       (NL + "Share of damage: ", GS), (NL + "Events: ", EVT), (NL + "Deaths: ", DTH),
                                       (NL + "Damage ($B): ", DMG_B)))]))

# ===========================================================================
# D2  HAZARD ANATOMY  (Member 2)
# ===========================================================================
add(Sheet("V5 Killers vs Costers", ev, rows=DTH.full, cols=DMG_M.full,
          title="V5  Killers vs. costers",
          subtitle="Log-log: up = deaths, right = damage ($M, 2025). Bubble = event type, size = events. Note = 2016-25 baseline.",
          bool_filters=[GF_E, E("Kills and Costs")], log_axes=[(DTH.full, "rows"), (DMG_M.full, "cols")],
          annotations=[
              {"x_axis": DMG_M.full, "x": 9.5, "y_axis": DTH.full, "y": 2190, "dx": 70, "dy": 30, "width": 120,
               "runs": [(f"Heat: {ANN.get('heat_types_deaths', 4011):,} deaths, ", True, "#b3262d", 8),
                        (f"${ANN.get('heat_types_damage_M', 9.5):.1f}M", False, INK, 8)]}],
          panes=[Pane(mark="Circle", color=E("Hazard Category"), size=EVT, lod=[E("Event Type")], text=[E("Event Type")],
                      labels=True, opacity=0.8, mark_size=2.4, tooltip=[INJ, E("Damage per Event", "usr", "qk")],
                      tooltip_runs=tip(("#", E("Event Type")), ("\nCategory: ", E("Hazard Category")), ("\nEvents: ", EVT),
                                       ("\nDeaths: ", DTH), ("\nInjuries: ", INJ), ("\nDamage ($M, 2025): ", DMG_M),
                                       ("\nAverage damage per event: ", E("Damage per Event", "usr", "qk"))))]))

GF_T = T("Global Filter")
add(Sheet("V6 Tornado Tracks", tr, rows=T("Latitude", "avg", "qk").full, cols=T("Longitude", "avg", "qk").full, map_view=True,
          title="V6  Tornado tracks: who gets hit in the dark?",
          subtitle="Every tornado path, lower 48 (touch-down to lift-off). Dark = night (20:00-05:59), light = day. Click a track for its NOAA record.",
          bool_filters=[GF_T], cat_filters=[(T("State"), ["Alaska", "Hawaii"], True)],
          annotations=[
              {"x_axis": T("Longitude", "avg", "qk").full, "x": -88.5, "y_axis": T("Latitude", "avg", "qk").full, "y": 33.0,
               "dx": 40, "dy": 60, "width": 170,
               "runs": [("2016-25 baseline. South: ", True, INK, 8),
                        (f"{ANN.get('south_tornado_night_share', .315):.0%} of tornadoes at night, "
                         f"{ANN.get('south_tornado_night_death_share', .579):.0%} of deaths", False, INK, 8)]},
              {"x_axis": T("Longitude", "avg", "qk").full, "x": -99.5, "y_axis": T("Latitude", "avg", "qk").full, "y": 38.0,
               "dx": -110, "dy": -45, "width": 140,
               "runs": [("Great Plains: ", True, INK, 9), ("mostly daytime", False, INK, 9)]}],
          panes=[Pane(mark="Line", color=T("Time of Day"), lod=[T("Event ID", "none", "ok")],
                      path=T("Point", "none", "ok"), opacity=0.75, mark_size=0.6,
                      tooltip=[T("Begin Date", "none", "ok"), T("State"), T("County"), T("Tornado Length (mi)", "sum", "qk"),
                               T("Deaths", "max", "qk"), T("Total Damage", "max", "qk")],
                      tooltip_runs=tip(("#", T("Tornado Rating")), (" tornado, ", T("Begin Date", "none", "ok")), (", ", T("Time of Day")),
                                       ("\n", T("County")), (", ", T("State")),
                                       ("\nPath length (mi): ", T("Tornado Length (mi)", "sum", "qk")),
                                       ("\nDeaths: ", T("Deaths", "max", "qk")),
                                       ("\nDamage (2025 $): ", T("Total Damage", "max", "qk")),
                                       ("\nNOAA event ID: ", T("Event ID", "none", "ok"))))]))

KX, KYC, KYL = K("X", "avg", "qk"), K("Y Cell", "avg", "qk"), K("Y Label", "avg", "qk")
DC = K("Diel Class", "usr", "nk")
CLOCK_X = (-1.42, 1.42)
add(Sheet("V7 Hour of Day", ck, rows=f"({KYC.full} + {KYL.full})", cols=KX.full,
          title="V7  The 24-hour clock of each hazard",
          subtitle=("Radial heatmap, because hour of day is cyclic: 23:00 sits next to midnight. Ring = hazard, angle = local start "
                    "hour, colour = that hour's share of the hazard's events against an even 1/24 (diverging, cream = even). "
                    "Convective hazards peak at 15-19 h; the midnight spikes of heat, cold and fog are day-long events logged at 00:00."),
          bool_filters=[K("Global Filter")], context=True, no_grid=True, fold=[(KYL.full, "rows")],
          axis_ranges=[(KX.full, "cols", *CLOCK_X), (KYC.full, "rows", -1.72, 1.17), (KYL.full, "rows", -1.72, 1.17)],
          hide_axes=[(KX.full, "cols"), (KYC.full, "rows"), (KYL.full, "rows")],
          panes=[Pane(mark="Polygon"),
                 Pane(mark="Polygon", pane_id=1, y_axis=KYC.full, color=DC, path=K("Vertex", "none", "ok"),
                      lod=[K("Hazard Category"), K("Hour (local)", "none", "ok")],
                      tooltip=[K("Events", "sum", "qk"), K("Deaths", "sum", "qk"), K("Hour Share", "usr", "qk"), K("Diel Index", "usr", "qk"),
                               K("Hour Label")],
                      tooltip_runs=tip(("#", K("Hazard Category")), (", ", K("Hour Label")), " local",
                                       (NL + "Events starting this hour: ", K("Events", "sum", "qk")),
                                       (NL + "Share of this hazard's events: ", K("Hour Share", "usr", "qk")),
                                       (NL + "Times an even 1/24 share: ", K("Diel Index", "usr", "qk")),
                                       (NL + "Deaths: ", K("Deaths", "sum", "qk")))),
                 Pane(mark="Text", pane_id=2, y_axis=KYL.full, text=[K("Label")], lod=[K("Label ID")],
                      label_runs=[("", K("Label"), False, 8, INK)])]))

TL = E("Tornado Length (mi)", "avg", "qk")
add(Sheet("V8 EF Rating Paths", ev, rows=TL.full, cols=E("Tornado Rating", "none", "ok").full,
          title="V8  How much longer are stronger tornadoes?",
          subtitle="How to read: each dot is one tornado; the box holds the middle half, the line inside is the median (log scale).",
          bool_filters=[GF_E], cat_filters=[(E("Event Type"), ["Tornado"], False), (E("Tornado Rating", "none", "ok"), ["EF-Unknown"], True)],
          log_axes=[(TL.full, "rows")],
          panes=[Pane(mark="Circle", color=E("Tornado Rating", "none", "ok"), lod=[E("Event ID", "none", "ok")], opacity=0.45,
                      mark_size=0.6, tooltip=[E("State"), E("Begin Date", "none", "ok"), DTH, E("Total Damage", "sum", "qk")],
                      reflines=[{"axis": TL.full, "value": TL, "formula": "average", "scope": "per-cell", "boxplot": True}],
                      tooltip_runs=tip(("#", E("Tornado Rating", "none", "ok")), (" tornado, ", E("State")),
                                       ("\nDate: ", E("Begin Date", "none", "ok")), ("\nPath length (mi): ", TL),
                                       ("\nDeaths: ", DTH), ("\nDamage (2025 $): ", E("Total Damage", "sum", "qk"))))]))

# ===========================================================================
# D3  THE HUMAN TOLL  (Member 3)
# ===========================================================================
GF_A = A("Global Filter")
FAT = A("Fatalities", "usr", "qk")
kpi("KPI Fatalities", fa, FAT, "People killed", color="#b3262d", filt=GF_A)
kpi("KPI Vehicle", fa, A("Vehicle Share", "usr", "qk"), "Died in a vehicle", filt=GF_A)
kpi("KPI Indirect", fa, A("Indirect Share", "usr", "qk"), "Indirect deaths", filt=GF_A)
kpi("KPI Median Age", fa, A("Median Age", "usr", "qk"), "Median age at death", filt=GF_A)
kpi("KPI Over 65", fa, A("Over 65 Share", "usr", "qk"), "Aged 65 or older", filt=GF_A)

PYR = A("Pyramid Count", "usr", "qk")
add(Sheet("V9 Age-Sex Pyramid", fa, rows=A("Age Group").full, cols=PYR.full,
          title="V9  Who is killed?", subtitle="Fatalities by age group and sex (males left, females right).",
          bool_filters=[GF_A], cat_filters=[(A("Sex"), ["Male", "Female"], False), (A("Age Group"), ["Unknown"], True)],
          sorts=[(A("Age Group"), A("Age Order", "min", "qk"), "DESC", "rows")],
          panes=[Pane(mark="Bar", color=A("Sex"), tooltip=[FAT],
                      tooltip_runs=tip(("#", A("Sex")), (", aged ", A("Age Group")), ("\nFatalities: ", FAT)))]))

QX, QYP, QYL = Q("X", "avg", "qk"), Q("Y Poly", "avg", "qk"), Q("Y Lab", "avg", "qk")
SET_AXES = ["Hazard", "Direct or indirect", "Place of death", "Age at death"]
add(Sheet("V10 Where People Die", ps, rows=f"({QYP.full} + {QYL.full})", cols=QX.full,
          title="V10  How each hazard kills: parallel sets",
          subtitle=("Every death record flows hazard > direct/indirect > place of death > age. Ribbon width = deaths, colour = hazard. "
                    "Scope: 2016-2025 totals; follows Hazard and Region, not the year or ENSO controls. Counts on hover."),
          bool_filters=[Q("Global Filter")], no_grid=True, fold=[(QYL.full, "rows")],
          axis_ranges=[(QX.full, "cols", -1.02, 3.8), (QYP.full, "rows", -0.21, 1.02), (QYL.full, "rows", -0.21, 1.02)],
          hide_axes=[(QX.full, "cols"), (QYP.full, "rows"), (QYL.full, "rows")],
          annotations=[{"x_axis": QX.full, "x": k, "y_axis": QYP.full, "y": -0.12, "dx": 0, "dy": 0, "width": 170,
                        "runs": [(t, True, INK, 9)]} for k, t in enumerate(SET_AXES)],
          panes=[Pane(mark="Polygon"),
                 Pane(mark="Polygon", pane_id=1, y_axis=QYP.full, color=Q("Colour Key"), lod=[Q("Shape ID"), Q("Hazard Category")],
                      path=Q("Vertex", "none", "ok"), opacity=0.72,
                      tooltip=[Q("Axis"), Q("From"), Q("To"), Q("Deaths", "min", "qk"), Q("Share", "min", "qk")],
                      tooltip_runs=tip(("#", Q("From")), (" > ", Q("To")), (NL + "", Q("Axis")),
                                       (NL + "Hazard: ", Q("Hazard Category")),
                                       (NL + "Deaths: ", Q("Deaths", "min", "qk")), (NL + "Share of all deaths shown: ", Q("Share", "min", "qk")))),
                 Pane(mark="Text", pane_id=2, y_axis=QYL.full, text=[Q("Label")], lod=[Q("Shape ID")],
                      label_runs=[("", Q("Label"), False, 8, INK)])]))

DPY, DPY2 = A("Deaths per Year", "usr", "qk"), A("Deaths per Year (dot)", "usr", "qk")
add(Sheet("V11 Fatality Change", fa, rows=A("Hazard Category").full, cols=f"({DPY.full} + {DPY2.full})",
          title="V11  Which hazards are killing more people than before?",
          subtitle="Dumbbell: deaths per year in two fixed 5-year windows, 2016-20 (light) vs 2021-25 (red). Ignores the year controls; follows hazard, region, ENSO.",
          bool_filters=[A("Window Filter")], context=True, fold=[(DPY2.full, "cols")], sorts=[(A("Hazard Category"), DPY, "DESC", "rows")],
          header_widths=[(A("Hazard Category").full, 150)], hide_axes=[(DPY2.full, "cols")], header_font=8, hide_field_labels=True,
          panes=[Pane(mark="Circle"),
                 Pane(mark="Line", lod=[A("Period")], path=A("Period"), mark_size=2.2, mark_color="#c7d7ea", pane_id=1, x_axis=DPY.full,
                      tooltip_runs=tip(("#", A("Hazard Category")), (NL + "Period: ", A("Period")), (NL + "Deaths per year: ", DPY))),
                 Pane(mark="Circle", color=A("Period"), mark_size=2.0, pane_id=2, x_axis=DPY2.full, text=[A("Change Label", "usr", "nk")], labels=True,
                      tooltip=[FAT],
                      tooltip_runs=tip(("#", A("Hazard Category")), (NL + "Period: ", A("Period")),
                                       (NL + "Average deaths per year: ", DPY2), (NL + "Total deaths: ", FAT)))]))

SX, SY = S_("Axis Pos", "avg", "qk"), S_("Scaled", "avg", "qk")
PC_AXES = ["Exposure\nevents / 100k / yr", "Economic loss\n$ / resident / yr", "Loss per event\n$k / event",
           "Lethality\ndeaths / 1k events", "Mortality\ndeaths / M / yr", "Morbidity\ninjuries / M / yr"]
add(Sheet("V12 State Fatality Rate", sp, rows=SY.full, cols=SX.full,
          title="V12  State impact profiles: parallel coordinates",
          subtitle=("One line per state on six per-capita axes, each log-scaled from the lowest state (bottom) to the highest (top). "
                    "Frequent crossings between neighbouring axes suggest inverse rank relationships; Spearman rho (report) quantifies them. "
                    "Hover a state to trace it; extremes labelled."),
          bool_filters=[S_("Global Filter")], context=True,
          axis_ranges=[(SX.full, "cols", 0.72, 6.3), (SY.full, "rows", -0.04, 1.34)],
          hide_axes=[(SX.full, "cols"), (SY.full, "rows")],
          annotations=[{"x_axis": SX.full, "x": k + 1, "y_axis": SY.full, "y": 1.25, "dx": 0, "dy": 0, "width": 120,
                        "runs": [(t.split(chr(10))[0], True, INK, 8), (chr(10) + t.split(chr(10))[1], False, MUTED, 7)]}
                       for k, t in enumerate(PC_AXES)],
          panes=[Pane(mark="Line", color=S_("Region"), lod=[S_("State")], path=S_("Axis", "none", "ok"), opacity=0.5, mark_size=0.6,
                      text=[S_("End Label", "usr", "nk")], labels=True,
                      tooltip=[S_("State Rate", "min", "qk"), S_("Axis Name"), S_("Axis Unit"), S_("Scaled", "avg", "qk")],
                      tooltip_runs=tip(("#", S_("State")), (" (", S_("Region")), ")", (NL + "", S_("Axis Name")), (": ", S_("State Rate", "min", "qk")),
                                       (" ", S_("Axis Unit")), (NL + "Position between lowest and highest state: ", S_("Scaled", "avg", "qk"))))]))

# ===========================================================================
# D4  DOES HELP FOLLOW HARM?  (Member 4)
# ===========================================================================
GF_C = C("Global Filter")
DPR = C("Damage per Resident", "usr", "qk")
DEC = C("Declarations", "usr", "qk")
kpi("KPI County Damage", cy, C("Damage ($B)", "usr", "qk"), "Damage in counties, 2025 $", color="#b3262d", filt=GF_C)
kpi("KPI Declared CY", cy, C("Declared County-Years", "usr", "qk"), "County-years with a declaration", filt=GF_C)
kpi("KPI Covered Share", cy, C("Covered Damage Share", "usr", "qk"), "Damage in county-years with a declaration", filt=GF_C)
kpi("KPI Declarations", cy, DEC, "County declarations (DR + EM)", filt=GF_C)

BIV = C("Bivariate Class")
add(Sheet("V13 County Damage Map", cy, rows=gen_lat(cy.name), cols=gen_lon(cy.name), map_view=True,
          title="V13  Damage and federal declarations, county by county",
          subtitle="Red = counties hit hard (over $20 per resident per year) but declared in under 1 year in 5; blue = hit hard and declared. Switch 'Map view' for all 9 classes.",
          bool_filters=[GF_C], context=True, cat_filters=[(C("State"), ["Alaska", "Hawaii"], True)], params_used=["Parameter 8"],
          panes=[Pane(mark="Multipolygon", color=C("Map Class"), lod=[C("State"), C("County"), BIV], geometry=True,
                      tooltip=[DPR, DEC, C("Damage ($M)", "usr", "qk"), C("County Annual DPR", "min", "qk"), C("County Declared Share", "min", "qk")],
                      tooltip_runs=tip(("#", C("County")), (", ", C("State")),
                                       (NL + "Damage per resident per year: ", C("County Annual DPR", "min", "qk")),
                                       (NL + "Share of years with a declaration: ", C("County Declared Share", "min", "qk")),
                                       (NL + "Total damage ($M, 2025): ", C("Damage ($M)", "usr", "qk")),
                                       (NL + "Class: ", BIV)))]))

add(Sheet("Bivariate Key", cy, rows=C("Response Class").full, cols=C("Damage Class").full,
          title="Key: number of counties", subtitle="Columns: damage $ per resident per year. Rows: share of years with a declaration.",
          bool_filters=[GF_C], context=True, no_grid=True,
          cat_filters=[(C("State"), ["Alaska", "Hawaii"], True)],
          panes=[Pane(mark="Square", color=BIV, text=[C("County FIPS", "ctd", "qk")], labels=True,
                      tooltip_runs=tip(("#", BIV), (NL + "Counties: ", C("County FIPS", "ctd", "qk"))))]))

add(Sheet("V14 Damage vs Declarations", cy, rows=DEC.full, cols=DPR.full,
          title="V14  Do federal declarations follow the damage?",
          subtitle="One dot per county (log x-axis); reference lines = medians, splitting four quadrants. Red = $100+ per resident, no declaration; gold = no declaration.",
          bool_filters=[GF_C, C("Has Damage")], log_axes=[(DPR.full, "cols")],
          annotations=[{"x_axis": DPR.full, "x": 2000, "y_axis": DEC.full, "y": 0, "dx": -170, "dy": -70, "width": 170,
                        "runs": [("2016-25 baseline: ", False, MUTED, 8), (f"{ANN.get('gap_counties', 131)} counties ", True, "#d1495b", 9),
                                 ("with $100+ per resident and no weather declaration", False, INK, 9)]}],
          palette_rules=[(C("Gap Status", "usr", "nk"), None, "palette", GAP_COLORS, False)],
          panes=[Pane(mark="Circle", color=C("Gap Status", "usr", "nk"), lod=[C("County FIPS"), C("County Label")], opacity=0.6,
                      mark_size=0.5, tooltip=[C("Damage ($M)", "usr", "qk")],
                      reflines=[{"axis": DPR.full, "value": DPR, "formula": "median", "scope": "per-table", "label": "median <Value>"},
                                {"axis": DEC.full, "value": DEC, "formula": "median", "scope": "per-table", "label": "median <Value>"}],
                      tooltip_runs=tip(("#", C("County Label")), ("\nDamage per resident: ", DPR),
                                       ("\nTotal damage ($M): ", C("Damage ($M)", "usr", "qk")),
                                       ("\nFederal declarations: ", DEC), ("\nStatus: ", C("Gap Status", "usr", "nk"))))]))

UNC = C("Uncovered Share", "usr", "qk")
add(Sheet("V15 Response Gap Counties", cy, rows="", cols="",
          title="V15  Where undeclared damage concentrates: county treemap",
          subtitle=("Area = damage in county-years with no federal weather declaration ($, 2025), nested by state; colour = that amount "
                    "as a share of the county's total damage. No declaration does not mean no assistance (state, insurance, other programmes)."),
          bool_filters=[GF_C, C("Has Damage")], palette_rules=[(UNC, "red_10_0", "interpolated", None, False)],
          panes=[Pane(mark="Square", size=C("Undeclared Damage ($M)", "usr", "qk"), color=UNC, lod=[C("State"), C("County Label")],
                      text=[C("County Label")], labels=True,
                      tooltip=[C("Undeclared Damage ($M)", "usr", "qk"), C("Damage ($M)", "usr", "qk"), DEC, C("Top Hazard"),
                               C("Population", "avg", "qk")],
                      tooltip_runs=tip(("#", C("County Label")),
                                       (NL + "Damage in years with no declaration ($M, 2025): ", C("Undeclared Damage ($M)", "usr", "qk")),
                                       (NL + "All damage ($M, 2025): ", C("Damage ($M)", "usr", "qk")),
                                       (NL + "Share in years with no declaration: ", UNC), (NL + "Federal declarations: ", DEC),
                                       (NL + "Main hazard (by count): ", C("Top Hazard"))))]))

FD = M_("Days to Declaration", "avg", "qk")
add(Sheet("V16 Declaration Lag", fm, rows=M_("Incident Group").full, cols=FD.full,
          title="V16  How long does a federal disaster declaration take?",
          subtitle="Days from incident start to the declaration date (not the date assistance arrives). Dot = one declaration; box line = median. Orange = emergency, blue = major disaster.",
          bool_filters=[M_("Global Filter")], header_widths=[(M_("Incident Group").full, 140)],
          panes=[Pane(mark="Circle", color=M_("Declaration Type"), lod=[M_("Disaster Number", "none", "ok")], opacity=0.55, mark_size=0.7,
                      reflines=[{"axis": FD.full, "value": FD, "formula": "average", "scope": "per-cell", "boxplot": True}],
                      tooltip=[M_("Declaration Title"), M_("State Abbr"), M_("Begin Date"), M_("Counties", "sum", "qk")],
                      tooltip_runs=tip(("#", M_("Declaration Title")), (" (", M_("State Abbr")), ")",
                                       (NL + "Type: ", M_("Declaration Type")), (NL + "Incident began: ", M_("Begin Date")),
                                       (NL + "Days to declaration: ", FD), (NL + "Counties designated: ", M_("Counties", "sum", "qk"))))]))

# ===========================================================================
# D5  HOW HAZARDS COMPOUND  (shared: V17 Ahmed, V18 Muhammad, V19 Zaid)
# ===========================================================================
GF_B = B_("Global Filter")
kpi("KPI Episodes", mk, B_("Episodes Total", "usr", "qk"), "Storm episodes (NOAA)", filt=GF_B)
kpi("KPI Compound", mk, B_("Compound Share", "usr", "qk"), "Episodes with 2+ event types", filt=GF_B)
kpi("KPI Compound Deaths", mk, B_("Compound Deaths", "usr", "qk"), "Deaths in 2+ type episodes", color="#b3262d", filt=GF_B)
kpi("KPI Compound Damage", mk, B_("Compound Damage", "usr", "qk"), "Damage in 4+ type episodes", color="#b3262d", filt=GF_B)

LC = X_("Lift Class", "usr", "nk")
add(Sheet("V17 Co-occurrence Matrix", mx, rows=X_("Type A").full, cols=X_("Col Key", "none", "ok").full,
          title="V17  Which hazards strike together? Adjacency matrix",
          subtitle=(f"All {NSJ['types_kept']} x {NSJ['types_kept']} event-type pairs in one clustered order (order fixed from 2016-2025). Colour = lift: "
                    f"episodes with both / episodes expected by chance, over the {NSJ['episodes_with_retained_types']:,} selected-period episodes with a "
                    "retained type. White = never together; lilac = 1-4 shared. Hazard keeps rows of that group."),
          bool_filters=[X_("Global Filter"), X_("Hazard Rows")], context=True, no_ctx=[X_("Hazard Rows")], no_grid=True,
          sorts=[(X_("Type A"), X_("Order A", "min", "qk"), "ASC", "rows")], header_widths=[(X_("Type A").full, 150)],
          header_font=8.5, hide_field_labels=True,
          panes=[Pane(mark="Square", color=LC, lod=[X_("Type B")], mark_size=3.2,
                      tooltip=[X_("Pair Episodes", "usr", "qk"), X_("Lift", "usr", "qk"), X_("Cond Prob", "usr", "qk"),
                               X_("nA", "min", "qk"), X_("nB", "min", "qk")],
                      tooltip_runs=tip(("#", X_("Type A")), (" + ", X_("Type B")),
                                       (NL + "Episodes with both: ", X_("Pair Episodes", "usr", "qk")),
                                       (NL + "Lift (observed / chance): ", X_("Lift", "usr", "qk")),
                                       (NL + "Share of row-type episodes that also had the column type: ", X_("Cond Prob", "usr", "qk")),
                                       (NL + "Episodes with the row type: ", X_("nA", "min", "qk")),
                                       (NL + "Episodes with the column type: ", X_("nB", "min", "qk")), (NL + "Class: ", LC)))]))

NX, NYE, NYN = N_("X", "avg", "qk"), N_("Y Edge", "avg", "qk"), N_("Y Node", "avg", "qk")
NET_X = (-1.3, 1.3)
add(Sheet("V18 Hazard Network", nw, rows=f"({NYE.full} + {NYN.full})", cols=NX.full,
          title="V18  The same network, node-link: force-directed layout",
          subtitle=("Network structure and strong-link thresholds (25+ episodes, lift 1.5+) are derived from 2016-2025; selected-period filters "
                    "update the observed episode counts within this fixed network. Width = shared episodes. Hazard keeps links touching it."),
          bool_filters=[N_("Global Filter"), N_("Hazard Links")], no_grid=True, fold=[(NYN.full, "rows")],
          axis_ranges=[(NX.full, "cols", *NET_X), (NYE.full, "rows", -1.06, 1.1), (NYN.full, "rows", -1.06, 1.1)],
          hide_axes=[(NX.full, "cols"), (NYE.full, "rows"), (NYN.full, "rows")],
          panes=[Pane(mark="Line"),
                 Pane(mark="Line", pane_id=1, y_axis=NYE.full, lod=[N_("Edge")], path=N_("End", "none", "ok"),
                      size=N_("Link Episodes", "usr", "qk"), mark_color="#7fa6cf", opacity=0.55,
                      tooltip=[N_("Decade Lift", "max", "qk")],
                      tooltip_runs=tip(("#", N_("Edge")), (NL + "Episodes with both: ", N_("Link Episodes", "usr", "qk")),
                                       (NL + "Lift over 2016-2025 (fixed baseline): ", N_("Decade Lift", "max", "qk")),
                                       (NL + "Episodes with both, 2016-2025: ", N_("Decade Episodes", "max", "qk")))),
                 Pane(mark="Circle", pane_id=2, y_axis=NYN.full, color=N_("Category A"), size=N_("Node Episodes", "usr", "qk"),
                      lod=[N_("Node"), N_("Type A")], text=[N_("Node Label")], labels=True, opacity=0.95,
                      tooltip=[N_("Degree", "max", "qk")],
                      tooltip_runs=tip(("#", N_("Node")), (" (", N_("Category A")), ")",
                                       (NL + "Episodes: ", N_("Node Episodes", "usr", "qk")),
                                       (NL + "Strong links, 2016-2025 network (degree): ", N_("Degree", "max", "qk"))))]))

BX, BY, BL = B_("XPos", "avg", "qk"), B_("Y Poly", "avg", "qk"), B_("Y Lab", "avg", "qk")
add(Sheet("V19 Episode Complexity", mk, rows=f"({BY.full} + {BL.full})", cols=BX.full,
          title="V19  Few compound episodes, most of the toll: share-flow bars",
          subtitle=("100% bars split episodes, deaths, injuries and damage by the number of distinct event types in the episode; ribbons join "
                    "a class, so a band that widens to the right punches above its frequency. Hazard keeps episodes whose main hazard it is."),
          bool_filters=[B_("Global Filter")], context=True, no_grid=True, fold=[(BL.full, "rows")],
          axis_ranges=[(BX.full, "cols", -0.3, 3.3), (BY.full, "rows", -0.3, 1.01), (BL.full, "rows", -0.3, 1.01)],
          hide_axes=[(BX.full, "cols"), (BY.full, "rows"), (BL.full, "rows")],
          annotations=[{"x_axis": BX.full, "x": m, "y_axis": BY.full, "y": -0.16, "dx": 0, "dy": 0, "width": 110,
                        "runs": [(t, True, INK, 9)]} for m, t in enumerate(["Episodes", "Deaths", "Injuries", "Damage"])],
          panes=[Pane(mark="Polygon"),
                 Pane(mark="Polygon", pane_id=1, y_axis=BY.full, color=B_("Fill Key"), lod=[B_("Shape")],
                      path=B_("Corner", "none", "ok"),
                      tooltip=[B_("Complexity Label"), B_("Share", "min", "qk"), B_("Column Name")],
                      tooltip_runs=tip(("#", B_("Complexity Label")), " episodes",
                                       (NL + "Share of all ", B_("Column Name")), (": ", B_("Share", "min", "qk")))),
                 Pane(mark="Text", pane_id=2, y_axis=BL.full, color=B_("Label Ink"), text=[B_("Share Label", "usr", "nk")],
                      lod=[B_("Complexity Label"), B_("Shape")])]))

# ===========================================================================
# Dashboards
# ===========================================================================
W, H = 1600, 860


def header(d, title, sub, who):
    d.text(run(title, bold=True, color="#ffffff", size=15) + run("\n" + sub, color="#d7dde5", size=9),
           0, 0, 1240, 76, bg=INK, pad=6)
    d.text(run(who, bold=True, color="#ffffff", size=9) + run("\nCS 366 Data Visualization, Fall 2026", color="#d7dde5", size=8),
           1240, 0, 360, 76, bg=INK, pad=6)


def controls(d, include=("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5", "Parameter 6")):
    widths = {"Parameter 1": 230, "Parameter 2": 230, "Parameter 3": 260, "Parameter 4": 200, "Parameter 5": 200,
              "Parameter 6": 230, "Parameter 7": 250, "Parameter 8": 300}
    total = sum(widths[p] for p in include)
    x = 0
    for p in include:
        w = int(widths[p] * W / total)
        d.param(p, x, 76, w, 48, mode="slider" if p in ("Parameter 1", "Parameter 2", "Parameter 7") else "compact")
        x += w


def legend_text(mapping, title="Hazard colours: "):
    s = run(title, bold=True, color=INK, size=9)
    for k, v in mapping.items():
        s += run("■ ", color=v, size=11) + run(k + "    ", color=INK, size=9)
    return s


dashboards = []

# ---------- Start Here ----------
d0 = Dash("Start Here", W, H)
d0.text(run("Storm Toll: A Decade of Severe Weather Impact on U.S. Communities, 2016-2025", bold=True, color="#ffffff", size=20)
        + run("\nAn analytical workbook for state emergency managers, FEMA regional planners, "
              "NWS warning coordinators, hazard researchers and catastrophe-risk analysts.", color="#d7dde5", size=12),
        0, 0, W, 130, bg=INK, pad=14)
intro = (run("The question", bold=True, size=13) +
         run("\nSevere weather caused hundreds of billions of dollars of damage and thousands of deaths in the United States "
             "over the last decade. Where, when and to whom does it do the most harm, how do hazards combine into compound "
             "episodes, and do federal disaster declarations reach the places that are hurt the most?", size=10, color=INK) +
         run("\n\nHow to use", bold=True, size=13) +
         run("\n1. The controls keep their value across pages. Click a state, county, hazard, age band or state line to filter a page; "
             "hover to highlight linked marks (a V17 row lights up its V18 node)."
             "\n2. Hover any mark for exact values; every subtitle states the encoding and its filter scope."
             "\n3. Click a tornado track (page 2) to open its NOAA record. Start Year after End Year is read as the swapped range.",
             size=10, color=INK) +
         run("\n\nWhat each control filters", bold=True, size=13) +
         run("\nYears + Region: ", bold=True, size=10) + run("every view except V10 (2016-2025 totals, Region only) and V11 "
             "(fixed 2016-20 vs 2021-25 windows).", size=10, color=INK) +
         run("\nHazard: ", bold=True, size=10) + run("pages 1-3. Page 4 has no hazard key (county-year totals, FEMA incident types). "
             "Page 5: V17 keeps rows of that group, V18 links touching it, V19 and its KPIs episodes whose main hazard it is.", size=10, color=INK) +
         run("\nENSO phase: ", bold=True, size=10) + run("pages 1-3 and 5 except V10; not page 4 (annual county and declaration tables).",
             size=10, color=INK) +
         run("\nFixed baselines: ", bold=True, size=10) + run("V17 order, V18 layout and links, and numbers marked '2016-25 baseline' are "
             "computed from the full decade. A declaration is a FEMA decision date; no declaration does not mean no assistance.",
             size=10, color=INK))
d0.text(intro, 0, 130, 900, 558, pad=12)
pages = (run("The five pages (19 views)", bold=True, size=13) +
         run("\n1  Where & When", bold=True, size=10) + run("  tile-grid map, decade calendar, seasonal small multiples, Cleveland dot plot.", size=9, color=MUTED) +
         run("\n2  Hazard Anatomy", bold=True, size=10) + run("  radial 24-hour heatmap, night/day tornado tracks, log-log killers vs. costers, EF box plots.", size=9, color=MUTED) +
         run("\n3  The Human Toll", bold=True, size=10) + run("  parallel sets of every death record, age-sex pyramid, fixed-window dumbbell, parallel coordinates.", size=9, color=MUTED) +
         run("\n4  Do Declarations Follow Harm?", bold=True, size=10) + run("  bivariate county map, median quadrants, treemap of undeclared damage, days-to-declaration box plots.", size=9, color=MUTED) +
         run("\n5  How Hazards Compound", bold=True, size=10) + run("  seriated lift matrix, force-directed episode network, share-flow bars.", size=9, color=MUTED) +
         run("\n\nObjectives (task abstraction)", bold=True, size=13) +
         run("\nO1 Locate", bold=True, size=10) + run(" hotspots of impact (V1)", size=9, color=INK) +
         run("\nO2 Discover", bold=True, size=10) + run(" temporal, seasonal and diurnal patterns (V2, V3, V6, V7)", size=9, color=INK) +
         run("\nO3 Compare", bold=True, size=10) + run(" hazard severity and compound-event consequences (V4, V5, V8, V17-V19)", size=9, color=INK) +
         run("\nO4 Summarize", bold=True, size=10) + run(" human vulnerability and state mortality profiles (V9-V12)", size=9, color=INK) +
         run("\nO5 Identify", bold=True, size=10) + run(" geographic gaps in federal declaration coverage (V13-V16)", size=9, color=INK))
d0.text(pages, 900, 130, 700, 558, pad=12)
src = (run("Data (7 public sources, joined in a documented Python pipeline)", bold=True, size=10) +
       run("\nNOAA NCEI Storm Events (details, fatalities, locations; 2016-2025)   |   Census county population "
           "estimates (V2019, V2025)   |   OpenFEMA Declarations Summaries v2   |   NOAA CPC Oceanic "
           "Nino Index   |   NWS zone-county file   |   BLS CPI-U via FRED (2025 dollars).", size=8, color=MUTED) +
       run("\nDownloaded 29 Nov 2026; NOAA revises recent years for up to 18 months. "
           "Network views use NOAA episode IDs (one storm system, one forecast office).", size=8, color=MUTED))
d0.text(src, 0, 688, W, 122, pad=8)
TEAM = json.loads((ROOT / "team.json").read_text())
OWN = TEAM["owners"]
d0.text(run("Team: ", bold=True, size=10) + run("   |   ".join(TEAM["members"]) + "     Group: " + TEAM["group"],
                                                size=10, color=INK), 0, 810, W, 50, pad=10)
dashboards.append(d0)


def swatches(title, mapping, size=9):
    s = run(title, bold=True, color=INK, size=size)
    for k, v in mapping.items():
        s += run("■ ", color=v, size=size + 2) + run(k + "   ", color=INK, size=size)
    return s


# ---------- D1 ----------
d1 = Dash("1 Where & When", W, H)
header(d1, "1  Where and when does severe weather hit hardest?",
       "Pick a metric, years, hazard, region or ENSO phase. Click a state or a hazard to filter the page; hover a hazard to highlight it.",
       "Page owner: " + OWN["1"])
controls(d1, ("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5", "Parameter 6"))
for i, n in enumerate(["KPI Events", "KPI Deaths", "KPI Injuries", "KPI Damage", "KPI Billion"]):
    d1.sheet(n, i * 320, 124, 320, 70, show_title=False)
d1.sheet("V1 State Impact Map", 0, 194, 800, 326)
d1.sheet("V2 Decade Calendar", 800, 194, 800, 248)
TIERS = ["#fee5d9", "#fcae91", "#fb6a4a", "#de2d26", "#a50f15"]
d1.text(run("Damage per week:  ", bold=True, color=INK, size=8) +
        "".join(run("■", color=c, size=10) + run(" " + t + "   ", color=INK, size=8)
                for c, t in zip(TIERS, ["<$10M", "$10M-100M", "$100M-1B", "$1B-10B", ">$10B"])) +
        run("\nDeaths per week:  ", bold=True, color=INK, size=8) +
        "".join(run("■", color=c, size=10) + run(" " + t + "   ", color=INK, size=8)
                for c, t in zip(TIERS, ["0-4", "5-14", "15-29", "30-59", "60+"])) +
        run("\nBaseline 2016-25, 2025 $: ", bold=True, color=INK, size=8) +
        run(f"Harvey, wk of 20 Aug 2017 ${CAL.get('harvey_week_B', 53.0)}B | Camp Fire ${CAL['top_damage'][1][1]}B | "
            f"Michael ${CAL['top_damage'][2][1]}B | heat, Jul 2023: {CAL['top_deaths'][0][1]} deaths",
            color=INK, size=8), 800, 442, 800, 78, bg="#ffffff", border=True, pad=3)
d1.sheet("V3 Seasonal Profiles", 0, 520, 800, 310)
d1.sheet("V4 Share Dot Plot", 800, 520, 800, 310)
d1.text(legend_text(HAZ_COLORS), 0, 830, W, 30, bg="#f4f5f7", pad=2)
dashboards.append(d1)

# ---------- D2 ----------
d2 = Dash("2 Hazard Anatomy", W, H)
header(d2, "2  What kind of storm hurts us, and how?",
       "When in the day each hazard strikes, where tornadoes track at night, which hazards kill vs. cost, and how path length scales with EF rating.",
       "Page owner: " + OWN["2"])
controls(d2, ("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5"))
d2.sheet("V7 Hour of Day", 0, 124, 620, 690)
d2.sheet("V6 Tornado Tracks", 620, 124, 980, 400)
d2.sheet("V5 Killers vs Costers", 620, 524, 490, 290)
d2.sheet("V8 EF Rating Paths", 1110, 524, 490, 290)
d2.text(swatches("V7 clock, hour vs. an even 1/24 share:  ", DIEL_COLORS, 8) + run("\n", size=4) +
        swatches("Hazards: ", HAZ_COLORS, 8) + run("  Tracks: ", bold=True, color=INK, size=8) +
        run("■ ", color="#1F2A37", size=10) + run("night  ", color=INK, size=8) + run("■ ", color="#F3C98B", size=10) +
        run("day", color=INK, size=8), 0, 814, W, 46, bg="#f4f5f7", pad=2)
dashboards.append(d2)

# ---------- D3 ----------
d3 = Dash("3 The Human Toll", W, H)
header(d3, "3  Who dies in severe weather, and how?",
       "Person-level fatality records and state profiles. Hover a ribbon or a hazard to link the views; click an age band or a state line to filter.",
       "Page owner: " + OWN["3"])
controls(d3, ("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5"))
for i, n in enumerate(["KPI Fatalities", "KPI Vehicle", "KPI Indirect", "KPI Median Age", "KPI Over 65"]):
    d3.sheet(n, i * 320, 124, 320, 70, show_title=False)
d3.sheet("V10 Where People Die", 0, 194, 1060, 340)
d3.sheet("V9 Age-Sex Pyramid", 1060, 194, 540, 340)
d3.sheet("V11 Fatality Change", 0, 534, 600, 296)
d3.sheet("V12 State Fatality Rate", 600, 534, 1000, 296)
d3.text(legend_text(HAZ_COLORS, "Hazards: ") + run("   State lines (V12): ", bold=True, color=INK, size=9) +
        "".join(run("■ ", color=c, size=11) + run(k + "  ", color=INK, size=9) for k, c in REGION_COLORS.items()),
        0, 830, W, 30, bg="#f4f5f7", pad=2)
dashboards.append(d3)

# ---------- D4 ----------
d4 = Dash("4 Do Declarations Follow Harm", W, H)
header(d4, "4  Do federal disaster declarations follow the damage?",
       "County damage per resident vs. FEMA weather declarations (a declaration is a decision, not a payment). Years and Region apply; no hazard or ENSO key.",
       "Page owners: Ahmed (V13-V14), Muhammad (V15), Zaid (V16)")
controls(d4, ("Parameter 1", "Parameter 2", "Parameter 4", "Parameter 8"))
for i, n in enumerate(["KPI County Damage", "KPI Declarations", "KPI Declared CY", "KPI Covered Share"]):
    d4.sheet(n, i * 400, 124, 400, 70, show_title=False)
d4.sheet("V13 County Damage Map", 0, 194, 660, 350)
d4.sheet("Bivariate Key", 660, 194, 290, 350)
d4.sheet("V14 Damage vs Declarations", 950, 194, 650, 350)
d4.sheet("V15 Response Gap Counties", 0, 544, 800, 286)
d4.sheet("V16 Declaration Lag", 800, 544, 800, 286)
d4.text(run("Map: ", bold=True, color=INK, size=9) +
        run("red axis = damage per resident per year (low <$3, high >$20); blue axis = share of years with a declaration. ", color=INK, size=9) +
        run("■ ", color=_BIV[0][2], size=11) + run("hurt, rarely declared   ", color=INK, size=9) +
        run("■ ", color="#4f86b8", size=11) + run("hurt, often declared   ", color=INK, size=9) +
        run("     Scatter: ", bold=True, color=INK, size=9) +
        "".join(run("■ ", color=c, size=11) + run(k + "   ", color=INK, size=9) for k, c in GAP_COLORS.items()) +
        run("   Treemap: ", bold=True, color=INK, size=9) + run("area = undeclared $, darker = larger share undeclared", color=INK, size=9),
        0, 830, W, 30, bg="#f4f5f7", pad=2)
dashboards.append(d4)

# ---------- D5 ----------
d5 = Dash("5 How Hazards Compound", W, H)
header(d5, "5  How do hazards compound within one storm episode?",
       "Episode = one storm system logged by one NWS office; event types sharing an episode form a network. Hazard selects a different subset in each view (see subtitles).",
       "Page owners: " + OWN.get("5", "Ahmed (V17), Muhammad (V18), Zaid (V19)"))
controls(d5, ("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5"))
for i, n in enumerate(["KPI Episodes", "KPI Compound", "KPI Compound Deaths", "KPI Compound Damage"]):
    d5.sheet(n, 740 + i * 215, 124, 215, 70, show_title=False)
d5.sheet("V17 Co-occurrence Matrix", 0, 124, 740, 690)
d5.sheet("V18 Hazard Network", 740, 194, 860, 370)
d5.sheet("V19 Episode Complexity", 740, 564, 860, 250)
d5.text(swatches("V17 lift (observed / chance):  ", LIFT_COLORS, 8) +
        run("\n", size=4) + swatches("V18 nodes: ", HAZ_COLORS, 8) + swatches("   V19: ", CPLX_COLORS, 8),
        0, 814, W, 46, bg="#f4f5f7", pad=2)
dashboards.append(d5)

# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
acts = [
    filter_action("ACT_D1_MAP", "Click a state to filter page 1", d1.name, "V1 State Impact Map", exclude="V1 State Impact Map"),
    filter_action("ACT_D1_HAZ", "Click a hazard to filter page 1", d1.name, "V4 Share Dot Plot", exclude="V4 Share Dot Plot",
                  fields=["Hazard Category"]),
    highlight_action("ACT_D1_HL", "Hover a hazard to highlight it", d1.name, "V3 Seasonal Profiles", ["Hazard Category"]),
    filter_action("ACT_D2_SCATTER", "Click an event type to filter page 2", d2.name, "V5 Killers vs Costers",
                  exclude="V5 Killers vs Costers", fields=["Hazard Category"]),
    url_action("ACT_D2_NOAA", "Open the NOAA record for this tornado", d2.name, "V6 Tornado Tracks",
               "https://www.ncdc.noaa.gov/stormevents/eventdetails.jsp?id=<" + T("Event ID", "none", "ok").full + ">"),
    highlight_action("ACT_D3_SETS", "Hover a ribbon to highlight its hazard", d3.name, "V10 Where People Die", ["Hazard Category"]),
    highlight_action("ACT_D3_DUMB", "Hover a hazard to highlight its ribbons", d3.name, "V11 Fatality Change", ["Hazard Category"]),
    filter_action("ACT_D3_AGE", "Click an age band to filter page 3", d3.name, "V9 Age-Sex Pyramid", exclude="V9 Age-Sex Pyramid",
                  fields=["Age Group"]),
    filter_action("ACT_D3_STATE", "Click a state line to filter page 3", d3.name, "V12 State Fatality Rate",
                  exclude="V12 State Fatality Rate", fields=["State"]),
    highlight_action("ACT_D3_STATE_HL", "Hover a state line to trace it", d3.name, "V12 State Fatality Rate", ["State"]),
    filter_action("ACT_D4_MAP", "Click a county to filter page 4", d4.name, "V13 County Damage Map", exclude="V13 County Damage Map"),
    highlight_action("ACT_D4_BIV", "Hover a class in the key to highlight it on the map", d4.name, "Bivariate Key", ["Bivariate Class"]),
    highlight_action("ACT_D5_MX", "Hover a matrix row to find the type in the network", d5.name, "V17 Co-occurrence Matrix", ["Type A"]),
    highlight_action("ACT_D5_NW", "Hover a node to find its row in the matrix", d5.name, "V18 Hazard Network", ["Type A"]),
]

# every sheet uses the global filter parameters
for sh in sheets:
    for p in ALL_FILTER_PARAMS:
        if p not in sh.params_used:
            sh.params_used.append(p)
    sh.params_used.append("Parameter 6")

DS_ALL = [ev, fa, cy, tr, fm, ck, sp, ps, mx, nw, mk]
xml = workbook_xml(DS_ALL, P, sheets, dashboards, acts, active=ACTIVE, use_map=True)
out = OUTDIR / f"{OUTNAME}.twbx"
package(xml, out, {d.csv: CLEAN / d.csv for d in DS_ALL})
(ROOT / "build").mkdir(exist_ok=True)
(ROOT / "build" / f"{OUTNAME}.twb").write_text(xml, encoding="utf-8")
import json as _json
(ROOT / "build" / "layout.json").write_text(_json.dumps({d.name: d.layout for d in dashboards}, indent=1))
print(out, f"{out.stat().st_size / 1e6:.1f} MB", len(sheets), "sheets", len(dashboards), "dashboards")
