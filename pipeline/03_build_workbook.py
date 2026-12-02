"""
Builds the Tableau workbook  "Storm_Toll_Dashboards.twbx"  from the cleaned tables.

Structure
---------
  Start Here                      - purpose, stakeholders, how to use, data sources
  D1  Where & When                - Member 1   (V1-V4)
  D2  Hazard Anatomy              - Member 2   (V5-V8)
  D3  The Human Toll              - Member 3   (V9-V12)
  D4  Does Help Follow Harm?      - Member 4   (V13-V16)

Global parameters (shared by every dashboard, every data source):
  Start Year, End Year, Hazard Category, Region, ENSO Phase, Impact Metric, Top N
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
    "Heat & Drought": "#D55E00", "Tropical Cyclone": "#E69F00", "Non-Convective Wind": "#555555",
    "Wildfire & Smoke": "#7A4A1E", "Coastal, Surf & Fog": "#F0E442",
}
EF_COLORS = {"EF0": "#fdd9c4", "EF1": "#fcae91", "EF2": "#fb6a4a", "EF3": "#de2d26", "EF4": "#a50f15",
             "EF5": "#4a0109", "EF-Unknown": "#c7c7c7"}
SEX_COLORS = {"Male": "#4e79a7", "Female": "#f28e2b"}
TIER_COLORS = {"1. Under $1": "#fff1e0", "2. $1 - $10": "#fdc58c", "3. $10 - $100": "#f68b3c",
               "4. $100 - $1,000": "#d3441c", "5. Over $1,000": "#7f1d0f"}
CUT_D, CUT_R = (3, 20), (0.2, 0.4)        # rounded from the data terciles ($2.93, $20.44 per resident-year; 20%, 30% of years)
DCL = ["1 <$3", "2 $3-20", "3 >$20"]
RCL = ["1 <20%", "2 20-39%", "3 40%+"]
_BIV = [["#e8e8e8", "#e4acac", "#c85a5a"], ["#b0d5df", "#ad9ea5", "#985356"], ["#64acbe", "#627f8c", "#574249"]]
BIV_COLORS = {f"{DCL[d]} | {RCL[r]}": _BIV[r][d] for d in range(3) for r in range(3)}
GAP_COLORS = {"Declared": "#2a6f97", "No declaration": "#b8c2cc", "Gap: high damage, no declaration": "#d1495b"}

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
    "Parameter 7": Param("Parameter 7", "Top N", "integer", 10, rng=(5, 25, 1)),
    "Parameter 8": Param("Parameter 8", "Map view", "string", "Highlight the response gap",
                         members=["Highlight the response gap", "All 9 classes"]),
}
PS, PE, PH, PR, PN, PM, PT, PV = (f"[Parameters].[Parameter {i}]" for i in range(1, 9))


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
               ("[:Measure Names]", {f"[{ev.name}].[usr:Events Share:qk]": "#8a96a3", f"[{ev.name}].[usr:Deaths Share:qk]": "#b3262d",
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
    Col("Fatalities", "integer", "measure", "quantitative", in_csv=False, fmt="n#,##0", formula="COUNT([Fatality ID])"),
    Col("Period", "string", in_csv=False, formula="IF [Year] <= 2020 THEN \"2016-2020\" ELSE \"2021-2025\" END"),
    Col("Deaths per Year", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Average deaths per year",
        formula="COUNT([Fatality ID]) / COUNTD([Year])"),
    Col("Deaths per Year (dot)", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Average deaths per year ",
        formula="COUNT([Fatality ID]) / COUNTD([Year])"),
    Col("Early Rate", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0",
        formula="{FIXED [Hazard Category]: SUM(IF [Year] <= 2020 THEN 1 ELSE 0 END)} / {FIXED : COUNTD(IF [Year] <= 2020 THEN [Year] END)}"),
    Col("Late Rate", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0",
        formula="{FIXED [Hazard Category]: SUM(IF [Year] > 2020 THEN 1 ELSE 0 END)} / {FIXED : COUNTD(IF [Year] > 2020 THEN [Year] END)}"),
    Col("Change Label", "string", "measure", "nominal", in_csv=False, caption="Change",
        formula=('IF MIN([Period]) = "2021-2025" THEN STR(INT(ROUND(MIN([Late Rate]), 0))) + "/yr (" + '
                 '(IF MIN([Late Rate]) >= MIN([Early Rate]) THEN "+" ELSE "" END) + '
                 'STR(INT(ROUND((MIN([Late Rate]) / MIN([Early Rate]) - 1) * 100, 0))) + "%)" END')),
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
               (A("Period").inst, {"2016-2020": "#8a96a3", "2021-2025": "#b3262d"})]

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
               (C("Map Class").inst, {**BIV_COLORS, "Hurt, rarely declared": "#c0392b", "Hurt, declared": "#8fa9bf",
                                      "Other counties": "#e9ebee"})]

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
          subtitle="Cleveland dot plot: share of all events (grey), deaths (red) and damage (orange). Click a hazard to filter the page.",
          bool_filters=[GF_E], context=True, measure_values=[ES, DS_, GS],
          sorts=[(E("Hazard Category"), DS_, "DESC", "rows")], header_widths=[(E("Hazard Category").full, 150)],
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
          subtitle="How to read: higher = more deaths, further right = more damage (both log scales). Bubble size = number of events.",
          bool_filters=[GF_E, E("Kills and Costs")], log_axes=[(DTH.full, "rows"), (DMG_M.full, "cols")],
          annotations=[
              {"x_axis": DMG_M.full, "x": 9.5, "y_axis": DTH.full, "y": 2190, "dx": 70, "dy": 25, "width": 190,
               "runs": [("Heat: ~4,000 deaths, ", True, "#b3262d", 9), ("under $10M of damage", False, INK, 9)]},
              {"x_axis": DMG_M.full, "x": 84082, "y_axis": DTH.full, "y": 259, "dx": -150, "dy": 55, "width": 170,
               "runs": [("Hurricanes: $84B damage, ", True, INK, 9), ("259 deaths", False, INK, 9)]}],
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
               "runs": [("Dixie Alley: ", True, INK, 9), ("31% of tornadoes strike at night, 58% of deaths", False, INK, 9)]},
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

HS = E("Hour Share", "usr", "qk")
add(Sheet("V7 Hour of Day", ev, rows=E("Hazard Category").full, cols=E("Hour (local)", "none", "ok").full,
          title="V7  What time of day does each hazard strike?",
          subtitle="Share of each category's events starting in each local hour (rows sum to 100%).",
          bool_filters=[GF_E], palette_rules=[(HS, "blue_10_0", "interpolated", None, False)], no_grid=True,
          header_widths=[(E("Hazard Category").full, 150)],
          panes=[Pane(mark="Square", color=HS, tooltip=[EVT],
                      tooltip_runs=tip(("#", E("Hazard Category")), (" at ", E("Hour (local)", "none", "ok")), ":00 local",
                                       ("\nShare of this hazard's events: ", HS), ("\nEvents: ", EVT)))]))

TL = E("Tornado Length (mi)", "avg", "qk")
add(Sheet("V8 EF Rating Paths", ev, rows=TL.full, cols=E("Tornado Rating", "none", "ok").full,
          title="V8  How much longer are stronger tornadoes?",
          subtitle="How to read: each dot is one tornado; the grey box holds the middle half, the line inside is the median (log scale).",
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

add(Sheet("V10 Where People Die", fa, rows=A("Location Group").full, cols=A("Hazard Category").full,
          title="V10  Where were victims when they died?",
          subtitle="Fatalities by place of death and hazard (36% of records with unknown/other location excluded). Click a cell to filter.",
          bool_filters=[GF_A], cat_filters=[(A("Location Group"), ["Other / unknown"], True)], sorts=[(A("Location Group"), FAT, "DESC", "rows"), (A("Hazard Category"), FAT, "DESC", "columns")],
          header_widths=[(A("Location Group").full, 150)], no_grid=True,
          palette_rules=[(FAT, "red_10_0", "interpolated", None, False)],
          panes=[Pane(mark="Square", color=FAT, text=[FAT], labels=True,
                      tooltip_runs=tip(("#", A("Hazard Category")), ("\nPlace of death: ", A("Location Group")),
                                       ("\nFatalities: ", FAT)))]))

DPY, DPY2 = A("Deaths per Year", "usr", "qk"), A("Deaths per Year (dot)", "usr", "qk")
add(Sheet("V11 Fatality Change", fa, rows=A("Hazard Category").full, cols=f"({DPY.full} + {DPY2.full})",
          title="V11  Which hazards are killing more people than before?",
          subtitle="Dumbbell chart: average deaths per year in 2016-2020 (grey) vs 2021-2025 (red). Longer bar = bigger change.",
          bool_filters=[GF_A], context=True, fold=[(DPY2.full, "cols")], sorts=[(A("Hazard Category"), DPY, "DESC", "rows")],
          header_widths=[(A("Hazard Category").full, 150)], hide_axes=[(DPY2.full, "cols")],
          panes=[Pane(mark="Circle"),
                 Pane(mark="Line", lod=[A("Period")], path=A("Period"), mark_size=2.2, mark_color="#c9cfd6", pane_id=1, x_axis=DPY.full,
                      tooltip_runs=tip(("#", A("Hazard Category")), (NL + "Period: ", A("Period")), (NL + "Deaths per year: ", DPY))),
                 Pane(mark="Circle", color=A("Period"), mark_size=2.0, pane_id=2, x_axis=DPY2.full, text=[A("Change Label", "usr", "nk")], labels=True,
                      tooltip=[FAT],
                      tooltip_runs=tip(("#", A("Hazard Category")), (NL + "Period: ", A("Period")),
                                       (NL + "Average deaths per year: ", DPY2), (NL + "Total deaths: ", FAT)))]))

DPM = A("Deaths per Million", "usr", "qk")
add(Sheet("V12 State Fatality Rate", fa, rows=A("State").full, cols=DPM.full,
          title="V12  Which states lose the most people per capita?",
          subtitle="Deaths per million residents over the selected years (Top N states).",
          bool_filters=[GF_A], params_used=["Parameter 7"], top_n=(A("State"), DPM, PT),
          sorts=[(A("State"), DPM, "DESC", "rows")], hide_axes=[(DPM.full, "cols")], no_grid=True,
          panes=[Pane(mark="Bar", mark_color="#4a5a6a", text=[DPM], labels=True, tooltip=[FAT, A("Region")],
                      tooltip_runs=tip(("#", A("State")), ("\nDeaths per million residents: ", DPM),
                                       ("\nFatalities: ", FAT)))]))

# ===========================================================================
# D4  DOES HELP FOLLOW HARM?  (Member 4)
# ===========================================================================
GF_C = C("Global Filter")
DPR = C("Damage per Resident", "usr", "qk")
DEC = C("Declarations", "usr", "qk")
kpi("KPI County Damage", cy, C("Damage ($B)", "usr", "qk"), "Damage in counties, 2025 $", color="#b3262d", filt=GF_C)
kpi("KPI Declared CY", cy, C("Declared County-Years", "usr", "qk"), "County-years with a declaration", filt=GF_C)
kpi("KPI Covered Share", cy, C("Covered Damage Share", "usr", "qk"), "Damage in declared county-years", filt=GF_C)
kpi("KPI Declarations", cy, DEC, "County declarations (DR + EM)", filt=GF_C)

BIV = C("Bivariate Class")
add(Sheet("V13 County Damage Map", cy, rows=gen_lat(cy.name), cols=gen_lon(cy.name), map_view=True,
          title="V13  Damage and federal response, county by county",
          subtitle="Red = counties hit hard (over $20 per resident per year) but declared in under 1 year in 5; blue-grey = hit hard and declared. Switch 'Map view' for all 9 classes.",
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
          title="V14  Does federal help follow the damage?",
          subtitle="One dot per county (log x-axis); grey lines = medians, splitting four quadrants. Red = $100+ per resident, no declaration.",
          bool_filters=[GF_C, C("Has Damage")], log_axes=[(DPR.full, "cols")],
          annotations=[{"x_axis": DPR.full, "x": 2000, "y_axis": DEC.full, "y": 0, "dx": -170, "dy": -70, "width": 170,
                        "runs": [("131 counties: ", True, "#d1495b", 9), ("$100+ per resident, no weather declaration", False, INK, 9)]}],
          palette_rules=[(C("Gap Status", "usr", "nk"), None, "palette", GAP_COLORS, False)],
          panes=[Pane(mark="Circle", color=C("Gap Status", "usr", "nk"), lod=[C("County FIPS"), C("County Label")], opacity=0.6,
                      mark_size=0.5, tooltip=[C("Damage ($M)", "usr", "qk")],
                      reflines=[{"axis": DPR.full, "value": DPR, "formula": "median", "scope": "per-table", "label": "median <Value>"},
                                {"axis": DEC.full, "value": DEC, "formula": "median", "scope": "per-table", "label": "median <Value>"}],
                      tooltip_runs=tip(("#", C("County Label")), ("\nDamage per resident: ", DPR),
                                       ("\nTotal damage ($M): ", C("Damage ($M)", "usr", "qk")),
                                       ("\nFederal declarations: ", DEC), ("\nStatus: ", C("Gap Status", "usr", "nk"))))]))

GDR = C("Gap Damage per Resident", "usr", "qk")
add(Sheet("V15 Response Gap Counties", cy, rows=C("County Label").full, cols=GDR.full,
          title="V15  The response gap: hardest-hit counties with no declaration",
          subtitle="Top N counties by damage per resident that received no weather declaration in the period.",
          bool_filters=[GF_C], params_used=["Parameter 7"], top_n=(C("County Label"), GDR, PT),
          sorts=[(C("County Label"), GDR, "DESC", "rows")], hide_axes=[(GDR.full, "cols")], no_grid=True,
          header_widths=[(C("County Label").full, 170)],
          panes=[Pane(mark="Bar", mark_color="#d1495b", text=[GDR], labels=True,
                      tooltip=[C("Damage ($M)", "usr", "qk"), C("Top Hazard"), C("Population", "avg", "qk")],
                      tooltip_runs=tip(("#", C("County Label")), ("\nDamage per resident: ", GDR),
                                       ("\nTotal damage ($M): ", C("Damage ($M)", "usr", "qk")),
                                       ("\nAverage population: ", C("Population", "avg", "qk")),
                                       ("\nMain hazard (by count): ", C("Top Hazard"))))]))

FD = M_("Days to Declaration", "avg", "qk")
add(Sheet("V16 Declaration Lag", fm, rows=M_("Incident Group").full, cols=FD.full,
          title="V16  How long does federal help take to arrive?",
          subtitle="How to read: each dot is one declaration; the line in each box is the median wait. Orange = emergency, blue = major disaster.",
          bool_filters=[M_("Global Filter")], header_widths=[(M_("Incident Group").full, 140)],
          panes=[Pane(mark="Circle", color=M_("Declaration Type"), lod=[M_("Disaster Number", "none", "ok")], opacity=0.55, mark_size=0.7,
                      reflines=[{"axis": FD.full, "value": FD, "formula": "average", "scope": "per-cell", "boxplot": True}],
                      tooltip=[M_("Declaration Title"), M_("State Abbr"), M_("Begin Date"), M_("Counties", "sum", "qk")],
                      tooltip_runs=tip(("#", M_("Declaration Title")), (" (", M_("State Abbr")), ")",
                                       (NL + "Type: ", M_("Declaration Type")), (NL + "Incident began: ", M_("Begin Date")),
                                       (NL + "Days to declaration: ", FD), (NL + "Counties designated: ", M_("Counties", "sum", "qk"))))]))

# ===========================================================================
# Dashboards
# ===========================================================================
W, H = 1600, 860


def header(d, title, sub, who):
    d.text(run(title, bold=True, color="#ffffff", size=15) + run("\n" + sub, color="#d7dde5", size=9),
           0, 0, 1240, 76, bg=INK, pad=6)
    d.text(run(who, bold=True, color="#ffffff", size=9) + run("\nCS 366 Data Visualization, Fall 2026", color="#d7dde5", size=8),
           1240, 0, 360, 76, bg=INK, pad=6)


def controls(d, include=("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5", "Parameter 6", "Parameter 7")):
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
        + run("\nAn interactive decision-support tool for state emergency managers, FEMA regional planners, "
              "National Weather Service warning coordinators and insurers.", color="#d7dde5", size=12),
        0, 0, W, 130, bg=INK, pad=14)
intro = (run("The question", bold=True, size=13) +
         run("\nSevere weather caused hundreds of billions of dollars of damage and thousands of deaths in the United States "
             "over the last decade. Where, when and to whom does it do the most harm, and does federal disaster help reach "
             "the places that are hurt the most?", size=11, color=INK) +
         run("\n\nHow to use", bold=True, size=13) +
         run("\n1. The controls at the top of every page (years, hazard, region, ENSO phase, impact metric, Top N) are shared "
             "by all four dashboards, so a choice made on one page carries to the others."
             "\n2. Click any map region, bar or heat-map cell to filter the rest of that page; click it again to clear."
             "\n3. Hover any mark for a detailed tooltip. Click the + on a Hazard Category header (e.g. V4) to drill down to the 44 event types."
             "\n4. Click a tornado track (page 2) to open its official NOAA event record in the browser.", size=11, color=INK))
d0.text(intro, 0, 130, 900, 470, pad=18)
pages = (run("The four pages", bold=True, size=13) +
         run("\n\n1  Where & When", bold=True, size=11) + run("\nTile-grid map, a decade calendar of every week, seasonal fingerprints, and who-kills-vs-who-costs.", size=10, color=MUTED) +
         run("\n\n2  Hazard Anatomy", bold=True, size=11) + run("\nWhich hazards kill vs. which cost money, tornado tracks, time-of-day risk.", size=10, color=MUTED) +
         run("\n\n3  The Human Toll", bold=True, size=11) + run("\nWho dies (age, sex), where they were, which states lose most people per capita.", size=10, color=MUTED) +
         run("\n\n4  Does Help Follow Harm?", bold=True, size=11) + run("\nBivariate map of damage vs. FEMA declarations, the response gap, and how long declarations take.", size=10, color=MUTED))
d0.text(pages, 900, 130, 700, 470, pad=18)
src = (run("Data (7 public sources, joined in a documented Python pipeline)", bold=True, size=11) +
       run("\nNOAA NCEI Storm Events Database (details, fatalities and locations files, 2016-2025)   |   U.S. Census Bureau county "
           "population estimates (Vintage 2019 and 2025)   |   OpenFEMA Disaster Declarations Summaries v2   |   NOAA CPC Oceanic "
           "Nino Index   |   NWS zone-county correlation file   |   BLS CPI-U via FRED (damage in 2025 dollars).", size=9, color=MUTED) +
       run("\nData downloaded 29 November 2026. NOAA revises recent years for up to 18 months; 2025 figures may still change.",
           size=9, color=MUTED))
d0.text(src, 0, 600, W, 160, pad=18)
TEAM = json.loads((ROOT / "team.json").read_text())
OWN = TEAM["owners"]
d0.text(run("Team: ", bold=True, size=10) + run("   |   ".join(TEAM["members"]) + "     Group: " + TEAM["group"],
                                                size=10, color=INK), 0, 760, W, 100, pad=18)
dashboards.append(d0)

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
        "".join(run("\u25a0", color=c, size=10) + run(" " + t + "   ", color=INK, size=8)
                for c, t in zip(TIERS, ["<$10M", "$10M-100M", "$100M-1B", "$1B-10B", ">$10B"])) +
        run("\nDeaths per week:  ", bold=True, color=INK, size=8) +
        "".join(run("\u25a0", color=c, size=10) + run(" " + t + "   ", color=INK, size=8)
                for c, t in zip(TIERS, ["0-4", "5-14", "15-29", "30-59", "60+"])) +
        run("\nNotable: ", bold=True, color=INK, size=8) +
        run("Aug 2017 Harvey ($53B in one week) | Nov 2018 Camp Fire | Oct 2018 Michael | Jul 2023 heat wave (350 deaths)",
            color=INK, size=8), 800, 442, 800, 78, bg="#ffffff", border=True, pad=3)
d1.sheet("V3 Seasonal Profiles", 0, 520, 800, 310)
d1.sheet("V4 Share Dot Plot", 800, 520, 800, 310)
d1.text(legend_text(HAZ_COLORS), 0, 830, W, 30, bg="#f4f5f7", pad=2)
dashboards.append(d1)

# ---------- D2 ----------
d2 = Dash("2 Hazard Anatomy", W, H)
header(d2, "2  What kind of storm hurts us, and how?",
       "Compare hazards by lives lost vs. money lost, see every tornado track, and find the hours of highest risk.",
       "Page owner: " + OWN["2"])
controls(d2, ("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5"))
d2.sheet("V5 Killers vs Costers", 0, 124, 800, 388)
d2.sheet("V6 Tornado Tracks", 800, 124, 800, 388)
d2.sheet("V7 Hour of Day", 0, 512, 800, 318)
d2.sheet("V8 EF Rating Paths", 800, 512, 800, 318)
d2.text(legend_text(HAZ_COLORS) + run("   Tracks: ", bold=True, color=INK, size=9) +
        run("■ ", color="#1F2A37", size=11) + run("night  ", color=INK, size=9) + run("■ ", color="#F3C98B", size=11) + run("day", color=INK, size=9),
        0, 830, W, 30, bg="#f4f5f7", pad=2)
dashboards.append(d2)

# ---------- D3 ----------
d3 = Dash("3 The Human Toll", W, H)
header(d3, "3  Who dies in severe weather, and where were they?",
       "Person-level fatality records. Click an age band, a place of death or a state to filter the page.",
       "Page owner: " + OWN["3"])
controls(d3, ("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5", "Parameter 7"))
for i, n in enumerate(["KPI Fatalities", "KPI Vehicle", "KPI Indirect", "KPI Median Age", "KPI Over 65"]):
    d3.sheet(n, i * 320, 124, 320, 70, show_title=False)
d3.sheet("V9 Age-Sex Pyramid", 0, 194, 560, 310)
d3.sheet("V10 Where People Die", 560, 194, 1040, 310)
d3.sheet("V11 Fatality Change", 0, 504, 800, 326)
d3.sheet("V12 State Fatality Rate", 800, 504, 800, 326)
d3.text(legend_text(HAZ_COLORS), 0, 830, W, 30, bg="#f4f5f7", pad=2)
dashboards.append(d3)

# ---------- D4 ----------
d4 = Dash("4 Does Help Follow Harm", W, H)
header(d4, "4  Does federal disaster help follow the damage?",
       "County damage per resident vs. FEMA weather declarations, and how long declarations take. Click a county to filter; hover a key cell to highlight it.",
       "Page owners: Ahmed (V13-V14), Muhammad (V15), Zaid (V16)")
controls(d4, ("Parameter 1", "Parameter 2", "Parameter 4", "Parameter 7", "Parameter 8"))
for i, n in enumerate(["KPI County Damage", "KPI Declarations", "KPI Declared CY", "KPI Covered Share"]):
    d4.sheet(n, i * 400, 124, 400, 70, show_title=False)
d4.sheet("V13 County Damage Map", 0, 194, 660, 350)
d4.sheet("Bivariate Key", 660, 194, 290, 350)
d4.sheet("V14 Damage vs Declarations", 950, 194, 650, 350)
d4.sheet("V15 Response Gap Counties", 0, 544, 760, 286)
d4.sheet("V16 Declaration Lag", 760, 544, 840, 286)
d4.text(run("Map: ", bold=True, color=INK, size=9) +
        run("red axis = damage per resident per year (low <$3, high >$20); blue axis = share of years with a declaration. ", color=INK, size=9) +
        run("■ ", color=_BIV[0][2], size=11) + run("hurt, rarely declared   ", color=INK, size=9) +
        run("■ ", color=_BIV[2][2], size=11) + run("hurt, often declared   ", color=INK, size=9) +
        run("     Scatter: ", bold=True, color=INK, size=9) +
        "".join(run("■ ", color=c, size=11) + run(k + "   ", color=INK, size=9) for k, c in GAP_COLORS.items()),
        0, 830, W, 30, bg="#f4f5f7", pad=2)
dashboards.append(d4)

# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
acts = [
    filter_action("ACT_D1_MAP", "Click a state to filter page 1", d1.name, "V1 State Impact Map", exclude="V1 State Impact Map"),
    filter_action("ACT_D1_HAZ", "Click a hazard to filter page 1", d1.name, "V4 Share Dot Plot", exclude="V4 Share Dot Plot",
                  fields=["Hazard Category"]),
    highlight_action("ACT_D1_HL", "Hover a hazard to highlight it", d1.name, "V3 Seasonal Profiles", ["Hazard Category"]),
    filter_action("ACT_D2_SCATTER", "Click an event type to filter page 2", d2.name, "V5 Killers vs Costers", exclude="V5 Killers vs Costers"),
    url_action("ACT_D2_NOAA", "Open the NOAA record for this tornado", d2.name, "V6 Tornado Tracks",
               "https://www.ncdc.noaa.gov/stormevents/eventdetails.jsp?id=<" + T("Event ID", "none", "ok").full + ">"),
    filter_action("ACT_D3_LOC", "Click a place of death to filter page 3", d3.name, "V10 Where People Die", exclude="V10 Where People Die"),
    filter_action("ACT_D3_AGE", "Click an age band to filter page 3", d3.name, "V9 Age-Sex Pyramid", exclude="V9 Age-Sex Pyramid"),
    filter_action("ACT_D3_STATE", "Click a state to filter page 3", d3.name, "V12 State Fatality Rate", exclude="V12 State Fatality Rate"),
    filter_action("ACT_D4_MAP", "Click a county to filter page 4", d4.name, "V13 County Damage Map", exclude="V13 County Damage Map"),
    highlight_action("ACT_D4_BIV", "Hover a class in the key to highlight it on the map", d4.name, "Bivariate Key", ["Bivariate Class"]),
]

# every sheet uses the global filter parameters
for sh in sheets:
    for p in ALL_FILTER_PARAMS:
        if p not in sh.params_used:
            sh.params_used.append(p)
    sh.params_used.append("Parameter 6")

xml = workbook_xml([ev, fa, cy, tr, fm], P, sheets, dashboards, acts, active=ACTIVE, use_map=True)
out = OUTDIR / f"{OUTNAME}.twbx"
package(xml, out, {f: CLEAN / f for f in ["storm_events_tableau.csv", "storm_fatalities.csv", "county_year_panel.csv", "tornado_tracks.csv", "fema_declarations.csv"]})
(ROOT / "build").mkdir(exist_ok=True)
(ROOT / "build" / f"{OUTNAME}.twb").write_text(xml, encoding="utf-8")
import json as _json
(ROOT / "build" / "layout.json").write_text(_json.dumps({d.name: d.layout for d in dashboards}, indent=1))
print(out, f"{out.stat().st_size / 1e6:.1f} MB", len(sheets), "sheets", len(dashboards), "dashboards")
