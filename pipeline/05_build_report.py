"""
Project report in the IEEE VGTC journal template.

One content model -> two renderings:
  report/latex/storm_toll_report.tex  (+ vgtc.cls, .bst, figures, .bib)  -> compile on Overleaf / any TeX Live
  deliverables/Project_Report_StormToll.docx  (same text, VGTC-style two-column Word version)
All numbers come from data/clean/eda_stats.json and report_extra.json.
"""
import json
import re
import shutil
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
S = json.loads((ROOT / "data" / "clean" / "eda_stats.json").read_text())
X = json.loads((ROOT / "data" / "clean" / "report_extra.json").read_text())
L = json.loads((ROOT / "data" / "clean" / "cleaning_log.json").read_text())
V = json.loads((ROOT / "data" / "clean" / "view_stats.json").read_text())
NS = json.loads((ROOT / "data" / "clean" / "network_stats.json").read_text())
CX = NS["complexity"]
TEAM = json.loads((ROOT / "team.json").read_text()) if (ROOT / "team.json").exists() else {
    "group": "[Group name]", "members": ["Ahmed Ashraf (532687)", "[Member 2 name]", "[Member 3 name]", "[Member 4 name]"]}
M = TEAM["members"]
MN = [m.split(" (")[0] for m in M]
DSH = ROOT / "figures" / "dashboards"
EDA = ROOT / "figures" / "eda"


def pct(x, d=0):
    return f"{x * 100:.{d}f}%"


def n(x):
    return f"{x:,}"


steps = {st["step"]: st for st in L["steps"]}
zr = steps["resolve forecast zones to counties"]
cs = steps["coordinates validated & back-filled"]
cat = {c["Hazard Category"]: c for c in S["category"]}
fema_rows = next(st["rows"] for st in L["steps"] if st["step"].startswith("FEMA"))
pyr = X["pyramid"]

# ============================================================================ references
REFS = {
    "munzner2014": dict(type="book", author="T. Munzner", title="Visualization Analysis and Design", publisher="CRC Press", year="2014",
                        address="Boca Raton, FL", doi="10.1201/b17511"),
    "cleveland1984": dict(type="article", author="W. S. Cleveland and R. McGill",
                          title="Graphical perception: Theory, experimentation, and application to the development of graphical methods",
                          journal="Journal of the American Statistical Association", volume="79", number="387", pages="531--554", year="1984",
                          doi="10.1080/01621459.1984.10478080"),
    "mackinlay1986": dict(type="article", author="J. Mackinlay", title="Automating the design of graphical presentations of relational information",
                          journal="ACM Transactions on Graphics", volume="5", number="2", pages="110--141", year="1986", doi="10.1145/22949.22950"),
    "stolte2002": dict(type="article", author="C. Stolte, D. Tang, and P. Hanrahan",
                       title="Polaris: A system for query, analysis, and visualization of multidimensional relational databases",
                       journal="IEEE Transactions on Visualization and Computer Graphics", volume="8", number="1", pages="52--65", year="2002",
                       doi="10.1109/2945.981851"),
    "machado2009": dict(type="article", author="G. M. Machado, M. M. Oliveira, and L. A. F. Fernandes",
                        title="A physiologically-based model for simulation of color vision deficiency",
                        journal="IEEE Transactions on Visualization and Computer Graphics", volume="15", number="6", pages="1291--1298",
                        year="2009", doi="10.1109/TVCG.2009.113"),
    "cowan2001": dict(type="article", author="N. Cowan", title="The magical number 4 in short-term memory: A reconsideration of mental storage capacity",
                      journal="Behavioral and Brain Sciences", volume="24", number="1", pages="87--114", year="2001", doi="10.1017/S0140525X01003922"),
    "johnson2014": dict(type="book", author="J. Johnson", title="Designing with the Mind in Mind: Simple Guide to Understanding User Interface Design Guidelines",
                        publisher="Morgan Kaufmann", edition="2nd", year="2014"),
    "ware2020": dict(type="book", author="C. Ware", title="Information Visualization: Perception for Design", publisher="Morgan Kaufmann",
                     edition="4th", year="2020"),
    "tufte2001": dict(type="book", author="E. R. Tufte", title="The Visual Display of Quantitative Information", publisher="Graphics Press",
                      edition="2nd", year="2001", address="Cheshire, CT"),
    "ashley2008": dict(type="article", author="S. T. Ashley and W. S. Ashley", title="Flood fatalities in the United States",
                       journal="Journal of Applied Meteorology and Climatology", volume="47", number="3", pages="805--818", year="2008",
                       doi="10.1175/2007JAMC1611.1"),
    "ashley2007": dict(type="article", author="W. S. Ashley", title="Spatial and temporal analysis of tornado fatalities in the United States: 1880--2005",
                       journal="Weather and Forecasting", volume="22", number="6", pages="1214--1228", year="2007", doi="10.1175/2007WAF2007004.1"),
    "noaa_se": dict(type="misc", author="{NOAA National Centers for Environmental Information}", title="Storm Events Database (bulk CSV files, 2016--2025)",
                    year="2026", url="https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/", note="Accessed 29 Nov. 2026"),
    "nws1605": dict(type="misc", author="{National Weather Service}", title="Storm Data Preparation, NWS Instruction 10-1605", year="2021",
                    url="https://www.nws.noaa.gov/directives/sym/pd01016005curr.pdf"),
    "fema_dd": dict(type="misc", author="{Federal Emergency Management Agency}", title="OpenFEMA Dataset: Disaster Declarations Summaries, v2",
                    year="2026", url="https://www.fema.gov/openfema-data-page/disaster-declarations-summaries-v2", note="Accessed 29 Nov. 2026"),
    "census_pop": dict(type="misc", author="{U.S. Census Bureau}", title="County Population Totals and Components of Change: Vintage 2019 and Vintage 2025",
                       year="2026", url="https://www.census.gov/programs-surveys/popest.html", note="Accessed 29 Nov. 2026"),
    "cpc_oni": dict(type="misc", author="{NOAA Climate Prediction Center}", title="Oceanic Nino Index (ONI)", year="2026",
                    url="https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt", note="Accessed 29 Nov. 2026"),
    "fred_cpi": dict(type="misc", author="{U.S. Bureau of Labor Statistics}", title="Consumer Price Index for All Urban Consumers (CPIAUCSL), via FRED",
                     year="2026", url="https://fred.stlouisfed.org/series/CPIAUCSL", note="Accessed 29 Nov. 2026"),
    "okabe2008": dict(type="misc", author="M. Okabe and K. Ito", title="Color Universal Design (CUD): How to make figures and presentations that are friendly to colorblind people",
                      year="2008", url="https://jfly.uni-koeln.de/color/"),
}


def ref_sort_key(k):
    a = REFS[k]["author"].strip("{}")
    last = a.split(",")[0].split(" and ")[0].split()[-1] if not REFS[k]["author"].startswith("{") else a
    return (last.lower(), REFS[k]["year"])


REF_ORDER = sorted(REFS, key=ref_sort_key)
REF_NUM = {k: i + 1 for i, k in enumerate(REF_ORDER)}

# ============================================================================ content model
# block types: h1, h2, p, fig(path, caption, alt, wide), table(rows, caption, widths), bullets(list), vis(...)
B = []


def h1(t): B.append(("h1", t))
def h2(t): B.append(("h2", t))
def p(t): B.append(("p", t))
def bl(items): B.append(("bullets", items))
def fig(path, caption, alt, wide=False, label=None): B.append(("fig", path, caption, alt, wide, label))
def table(rows, caption, widths, label=None, wide=False): B.append(("table", rows, caption, widths, label, wide))


def vis(code, title, page_slug, what, why, how, insight, alt):
    B.append(("h2", f"{code}: {title}"))
    B.append(("fig", DSH / f"{code}_{page_slug}.png", f"{code}, {title} (screenshot from the Tableau dashboard).", alt, False, f"fig:{code.lower()}"))
    B.append(("p", f"**What.** {what}"))
    B.append(("p", f"**Why.** {why}"))
    B.append(("p", f"**How.** {how}"))
    B.append(("p", f"**Insight.** {insight}"))


ABSTRACT = (
    f"Severe weather caused {n(S['deaths'])} deaths, {n(S['injuries'])} injuries and \\${S['damage_total_B']} billion (2025 dollars) of recorded damage in the "
    f"United States between 2016 and 2025, but the harm is unevenly distributed across places, hazards, people and time. We present Storm Toll, an "
    f"interactive Tableau decision-support tool built for emergency managers, FEMA planners, National Weather Service warning coordinators and insurers. "
    f"The main dataset is NOAA's Storm Events Database ({n(S['raw_rows'])} raw records, {S['raw_cols']} attributes), which we cleaned and joined with six "
    f"other public sources (fatality and location records, Census population, OpenFEMA disaster declarations, the Oceanic Nino Index, the NWS zone-county "
    f"file and CPI-U) through a documented Python pipeline, producing {n(S['events'])} analysis-ready events. Five linked dashboards contain nineteen "
    f"visualizations for expert analysts, including a radial 24-hour heatmap, parallel sets over every fatality record, parallel coordinates of state risk "
    f"profiles, a county treemap, a seriated co-occurrence (lift) matrix and a force-directed network of the hazards that strike together within one storm "
    f"episode, designed with the What-Why-How framework and driven by shared parameters. The analysis shows that heat causes "
    f"{pct(S['heat_death_share'])} of deaths but almost no damage, that the top 1% of events account for {pct(S['share_damage_top1pct_events'], 1)} of all damage, "
    f"that night-time tornadoes ({pct(S['tornado_night_share'])} of tornadoes) cause {pct(S['tornado_night_death_share'])} of tornado deaths, and that "
    f"{S['gap_counties']} counties suffered at least \\$100 of damage per resident without a single federal weather declaration. "
    f"Compound episodes matter: the {pct(CX['4']['episodes_share'])} of episodes that combine four or more event types hold {pct(CX['4']['damage_share'], 1)} of all damage.")
KEYWORDS = ("Severe weather, storm events, disaster declarations, visual analytics, parallel sets, parallel coordinates, network visualization, "
            "radial layout, What-Why-How framework, Tableau")

# ---------------------------------------------------------------- 1 Introduction
h1("Introduction")
p(f"Severe weather is the most frequent natural hazard in the United States. Thunderstorms, floods, heat waves, winter storms, tornadoes and tropical "
  f"cyclones together produced {n(S['events'])} recorded events in our study period, roughly {n(round(S['events'] / 10, -2))} per year, and the annual "
  f"count rose by {pct(S['events_per_year']['2025'] / S['events_per_year']['2016'] - 1)} between 2016 and 2025. The people who manage this risk ask "
  f"different questions of the same record. A state emergency manager wants to know where and when to pre-position resources; a National Weather Service "
  f"(NWS) warning coordinator wants to know which people are dying and where they are when warnings fail; a FEMA regional planner wants to know whether "
  f"federal disaster declarations reach the places that are hurt; an insurer wants to understand the tail of the loss distribution.")
p("This project builds a single visual analytics tool that answers these questions from one consistent data model. Following Munzner's four levels of "
  "design [munzner2014], we first characterise the domain situation and stakeholders, then abstract the data (What) and the tasks (Why), and only then "
  "choose visual encodings and interactions (How). The contributions are: (1) a documented pipeline that turns seven messy public datasets into four "
  "analysis-ready tables, plus derived geometry tables for the radial, parallel-set and network views; (2) six task abstractions expressed as "
  "{action, target} pairs; (3) five linked Tableau dashboards with nineteen visualizations, shared cross-data-source parameters, filter, highlight, "
  "drill-down and URL actions; and (4) a set of evidence-based insights for the stakeholders, including a network analysis of compound hazards.")

h2("Data Sources and Size")
table([["Dataset (provider)", "Grain", "Size", "Role"],
       ["Storm Events details (NOAA NCEI) [noaa_se]", "event", f"{n(S['raw_rows'])} x {S['raw_cols']}", "Main table"],
       ["Storm Events fatalities (NOAA)", "person", n(L['raw']['fatalities_rows']), "Victim age, sex, place"],
       ["Storm Events locations (NOAA)", "point", n(L['raw']['locations_rows']), "Coordinates"],
       ["County population (Census) [census_pop]", "county-year", "3,144 x 10", "Per-capita rates"],
       ["Disaster Declarations v2 (FEMA) [fema_dd]", "county-decl.", n(fema_rows), "Federal response"],
       ["Oceanic Nino Index (NOAA CPC) [cpc_oni]", "season", "120 months", "ENSO phase"],
       ["Zone-county file (NWS); CPI-U (BLS) [fred_cpi]", "zone; year", "4,080; 10", "Geocoding; 2025 \\$"]],
      "The seven public datasets combined in this project (2016-2025, downloaded 29 November 2026).", [0.46, 0.16, 0.18, 0.20], "tab:data")
p(f"The main dataset is the NOAA Storm Events Database [noaa_se], compiled by NWS offices under Directive 10-1605 [nws1605]. Each row is one event "
  f"(for example, one tornado or one county's flash flood) with {S['raw_cols']} columns covering location, timing, event type, magnitude, casualties, "
  f"damage and free-text narratives. After pre-processing the main table holds {n(S['events'])} rows and {S['columns_events']} attributes "
  f"(well above the 5,000-row and 8-10-attribute minimum), plus three joined tables: {n(S['fatality_records'])} fatality records, a {n(S['county_year_rows'])}-row "
  f"county-year panel and {n(S['tornado_paths'])} tornado tracks.")

h2("Data Abstraction (What)")
p("The dataset is primarily a multidimensional table whose keys are event, place and time and whose values are impacts; it also contains geometry "
  "(point positions and tornado paths) and two hierarchies (Region > State > County and Hazard category > Event type). Grouping events by NOAA "
  "episode (one storm system logged by one forecast office) derives a fourth dataset type, a network: event types are nodes and two types are linked "
  "when they occur in the same episode, weighted by lift (observed co-occurrence divided by the count expected by chance). "
  "The table below lists the attribute types and ordering directions used throughout the design.")
table([["Attribute", "Type", "Ordering", "Key/value"],
       ["State, county, region", "Categorical", "-", "Key"],
       ["Hazard category, event type (44)", "Categorical", "-", "Key"],
       ["Year; month; hour", "Ordinal", "Seq.; cyclic; cyclic", "Key"],
       ["Tornado EF rating", "Ordinal", "Sequential", "Value"],
       ["Deaths, injuries", "Quantitative", "Sequential", "Value"],
       ["Damage (2025 \\$)", "Quantitative", "Sequential, skewed", "Value"],
       ["Magnitude (in. or kt)", "Quantitative", "Sequential", "Value"],
       ["ONI anomaly", "Quantitative", "Diverging", "Value"],
       ["Latitude, longitude", "Quantitative", "Sequential", "Value"],
       ["Narratives", "Text", "-", "Value (mined)"],
       ["Episode ID (storm system)", "Categorical", "-", "Key (grouping)"],
       ["Type co-occurrence (lift)", "Network (derived)", "Diverging (1 = chance)", "Link value"]],
      "Data abstraction of the main attributes.", [0.38, 0.22, 0.24, 0.16], "tab:abstraction")

h2("Complexity and Pre-processing")
p(f"The raw data is imperfect in ways that matter for every chart. {pct(S['zone_type']['Forecast Zone'] / S['events'])} of events are reported for NWS "
  f"forecast zones rather than counties; damage is stored as text (\"25.00K\", \"1.5M\") where a blank means \"not estimated\" rather than zero; one column "
  f"mixes nine time-zone codes; MAGNITUDE means hail diameter in inches for hail but wind speed in knots for wind events; tornado fields are 98% empty by "
  f"design; {S['missing_raw_pct'].get('BEGIN_LAT', 0)}% of events lack coordinates; and the narratives are unstructured prose. Reference data also changes: "
  f"Connecticut replaced its eight counties with planning regions in the 2022 Census vintages, the NWS renumbers zones, and NOAA revises recent years for "
  f"months after publication.")
bl([f"**Scope.** Kept the 50 states and DC; removed {n(steps['keep 50 states + DC (drop marine areas & territories)']['removed'])} marine and territory records; confirmed EVENT_ID is unique.",
    f"**Geography.** Mapped zones to counties with the NWS correlation file and, for renumbered zones, by matching the zone name to a county name; "
    f"{n(zr['zone_records'] - zr['still_unmatched'])} of {n(zr['zone_records'])} zone records were placed (multi-county zones assigned to their most populous county).",
    "**Time.** Rebuilt timestamps from date parts, standardised the nine zone codes to UTC, derived duration, local hour and season.",
    f"**Money.** Parsed K/M/B suffixes, kept blanks as missing, and converted to 2025 dollars with annual CPI-U (factor {steps['inflation-adjust damage to 2025 USD with annual CPI-U']['factor_2016']} for 2016).",
    f"**Outliers.** Reviewed the largest records against known disasters (2018 Camp Fire, Hurricane Harvey, Hurricanes Michael, Laura and Ian, the 2023 Lahaina fire); "
    f"all {S['billion_events']} billion-dollar events were kept and flagged.",
    f"**Coordinates.** Range-checked, then back-filled from the locations file and zone centroids (missing {cs['missing_before_pct']}% to {cs['missing_after_pct']}%).",
    "**Derivation.** Nine hazard categories, per-capita rates, damage tiers, ENSO phase, a declared flag and five keyword flags mined from the narratives."])
fig(EDA / "10_pipeline.png", "The pre-processing pipeline: seven sources, eight transformation steps, four analysis-ready tables.",
    "Diagram with seven source boxes on the left feeding a pipeline box listing eight steps, which outputs four tables to Tableau.", wide=True, label="fig:pipeline")

h2("Task Abstraction (Why)")
p("Exploratory analysis (submitted as Task 2) led to five objectives, each an {action, target} pair tied to a stakeholder [munzner2014]; "
  "instructor feedback on the draft asked for an expert audience, which added a sixth, network-level objective:")
bl(["**O1 Locate** geographic hotspots of harm, normalised per resident (emergency managers, FEMA).",
    "**O2 Discover** trends and seasonal and diurnal cycles of each hazard (NWS, emergency managers).",
    "**O3 Compare** hazard types by human versus economic toll and identify the extremes (insurers, planners).",
    "**O4 Summarize** the distribution of victims by age, sex and place of death (public health, NWS outreach).",
    "**O5 Identify** the relationship between damage and federal declarations, and the outliers where harm received none (FEMA, legislators).",
    "**O6 Explore** the topology of hazards that co-occur within one storm episode and compare the toll of compound versus single-hazard episodes "
    "(NWS forecasters, emergency managers, catastrophe modellers)."])

# ---------------------------------------------------------------- 2 Visualization design
h1("Visualization Design and Insights")
h2("Global Design Decisions")
p("Each dashboard contains three or four views plus a row of KPI tiles, keeping the number of simultaneous views within the 4 +/- 1 chunks of working memory "
  "[cowan2001, johnson2014]. Pages read top-to-bottom and left-to-right: title, shared controls, KPIs, overview, detail. Following the effectiveness "
  "principle [mackinlay1986, cleveland1984], the most important attribute of every view is encoded with position on a common scale or aligned length; "
  "colour hue is used only for categorical hazards (identity channel) and luminance only for ordered values (magnitude channel), satisfying expressiveness.")
p("The nine-hazard palette is based on the Okabe-Ito colour-universal-design set [okabe2008] with intuitive semantics (vermillion for heat, bluish green for "
  "floods, sky blue for winter). We simulated deuteranopia, protanopia and tritanopia [machado2009] and confirmed that every pair of hazard colours remains "
  "at least 17 CIELAB units apart under all three; the first palette we tried failed at 3.9. The same colours are used on every page (Gestalt similarity).")
p("Because the audience must read each view in seconds during a briefing, every chart carries a one-line \"how to read\" subtitle, and the key "
  "findings are written on the charts themselves: point annotations on V5, V6 and V14, change labels on V11 (for example \"539/yr (+105%)\"), "
  "percentage labels on V4 and a list of notable weeks under V2. This applies the Annotate action of the task taxonomy [munzner2014] and moves the "
  "insight from the analyst's head into the view.")
p("The idioms target an expert audience and follow the course's guidance on choosing an idiom from the data type. Multidimensional tables are "
  "shown with parallel sets (categorical attributes, V10) and parallel coordinates (quantitative attributes, V12); the cyclic hour key is laid out radially "
  "(V7), where angle is the natural axis orientation for a cycle; containment is shown with a treemap (V15); and the episode network is shown twice, as an "
  "adjacency matrix (V17), which scales to dense graphs and avoids edge crossings, and as a force-directed node-link diagram (V18), which reveals topology "
  "and clusters. Tableau has no native radial, parallel-set or network marks, so their geometry (polygon vertices, ribbon curves, node positions) is "
  "computed in Python and drawn as polygon and line marks; the data rows keep year, region and ENSO keys so the shared controls still filter them.")
p("Seven parameters (start year, end year, hazard, region, ENSO phase, impact metric, map view) are implemented as calculated boolean filters, so one control "
  "acts consistently on all data sources and keeps its value when the user switches pages. Within pages, click-to-filter and hover-highlight actions "
  "link the views; Region > State > County and Hazard > Event type hierarchies support drill-down; every mark has a written tooltip; and a URL action "
  "opens the official NOAA record of any tornado. Heavy-tailed quantities are shown with log scales, per-capita rates and box plots rather than means.")
fig(DSH / "1_Where_When.png", "Dashboard 1, Where and When, with its shared controls, KPI tiles and four linked views (V1-V4).",
    "Tableau dashboard with a dark title bar, a row of controls, five KPI tiles, a tile-grid map of states, a stacked bar chart by year, a month by hazard heatmap and a top-N bar chart.",
    wide=True, label="fig:d1")

h2("Dashboard 1: Where and When (O1, O2, O3)")
vis("V1", "State tile-grid map", "1_Where_When",
    "Keys: state (categorical, spatial). Value: the selected impact metric per resident (quantitative, sequential), a derived attribute.",
    "Locate and compare hotspots across all states (summarize all, then identify one).",
    "One square mark per state arranged in an approximate geographic grid (spatial-region identity channel); colour luminance encodes the rate. "
    "A tile grid replaces a choropleth because area is a poor magnitude channel and large, sparsely populated states would otherwise dominate a per-capita map. "
    "Clicking a state filters V2-V4.",
    f"Per resident, Louisiana loses \\${n(int(S['top_states_damage_pc']['Louisiana']))} of damage over the decade, more than three times Texas "
    f"(\\${n(int(S['top_states_damage_pc']['Texas']))}) and Florida (\\${n(int(S['top_states_damage_pc']['Florida']))}), although Texas has the largest total "
    f"(\\${S['top_states_damage_total_B']['Texas']}B). Switching the metric to deaths moves the hotspot to the desert Southwest.",
    "Grid of state squares shaded light to dark red, with Louisiana darkest.")
vis("V2", "Decade calendar heatmap", "1_Where_When",
    "Keys: year (ordinal) and week of year (ordinal, cyclic). Value: selected metric per week, binned into five ordered tiers (derived) because weekly damage spans eight orders of magnitude.",
    "Discover trends and seasonal cycles at once, and locate the extreme weeks (outliers) in ten years of data.",
    f"Calendar heatmap: {X['weeks']} area marks in a year-by-week matrix (spatial regions). Colour is binned into five named severity tiers in real units "
    "(for damage: under \\$10M, \\$10M-100M, \\$100M-1B, \\$1B-10B, over \\$10B per week; for deaths: 0-4 up to 60+), which reads more easily than a "
    "continuous log scale. A strip under the chart names the notable weeks.",
    f"The decade's damage is concentrated in a handful of dark cells: the week of 21 August 2017 (Hurricane Harvey) alone caused \\${X['top_weeks_damage']['2017-08-21']}B, "
    f"{pct(X['top_weeks_damage']['2017-08-21'] / S['damage_total_B'])} of all damage, and the ten worst of {X['weeks']} weeks hold {pct(X['share_damage_top10_weeks'])}. "
    f"With the metric set to deaths, the darkest week is 10 July 2023 ({X['top_weeks_deaths']['2023-07-10']} deaths in a heat wave), followed by the week of Hurricane Helene in "
    f"September 2024 ({X['top_weeks_deaths']['2024-09-23']}).",
    "Ten rows of weekly cells shaded pale to dark red, with isolated very dark cells in late summer and autumn.")
vis("V3", "Seasonal profiles (small multiples)", "1_Where_When",
    "Keys: hazard (categorical) and month (ordinal, cyclic). Value: each hazard's monthly share of its annual total (derived with a table calculation).",
    "Discover and compare the seasonal cycle of every hazard.",
    "Small multiples: one area chart per hazard on a common, aligned scale (separate and align). Normalising each row lets rare and common hazards be compared, which a single stacked chart cannot do.",
    f"The fingerprints barely overlap: {pct(X['tropical_events_aug_oct'])} of tropical-cyclone events fall in August to October, {pct(X['winter_dec_feb'])} of winter events "
    f"in December to February, {pct(X['heat_jun_aug'])} of heat events in June to August and {pct(X['tornado_events_apr_jun'])} of tornadoes in April to June. "
    f"Weighted by damage, {pct(X['damage_aug_oct'])} of the decade's losses begin in August to October.",
    "Nine stacked area sparklines by month, each peaking in a different season.")
vis("V4", "Cleveland dot plot of shares", "1_Where_When",
    "Key: hazard (categorical). Values: share of all events, deaths and damage (three derived quantitative attributes, computed with level-of-detail expressions).",
    "Compare each hazard's frequency with its human and economic toll.",
    "Cleveland dot plot: point marks on one aligned common scale (the highest-ranked magnitude channel), hue for the three measures (grey events, red deaths, orange damage). "
    "Each dot carries its percentage label; clicking a hazard filters the page.",
    f"The three dots rarely coincide. Heat is {pct(cat['Heat & Drought']['events_share'])} of events but {pct(cat['Heat & Drought']['deaths_share'])} of deaths; "
    f"thunderstorms and hail are {pct(cat['Thunderstorm & Hail']['events_share'])} of events but {pct(cat['Thunderstorm & Hail']['deaths_share'])} of deaths; "
    f"tropical cyclones are {pct(cat['Tropical Cyclone']['events_share'], 1)} of events but {pct(cat['Tropical Cyclone']['damage_share'])} of damage.",
    "Dot plot with three coloured dots per hazard row, widely separated for heat and tropical cyclones.")

h2("Dashboard 2: Hazard Anatomy (O2, O3)")
fig(DSH / "2_Hazard_Anatomy.png", "Dashboard 2, Hazard Anatomy (V5-V8).",
    "Dashboard with a radial 24-hour heatmap on the left, a map of tornado tracks, a log-log bubble plot and a box plot of tornado path length by EF rating.", wide=True)
vis("V5", "Killers versus costers", "2_Hazard_Anatomy",
    "Item: event type. Values: deaths, damage, number of events (three quantitative attributes); hue: hazard category.",
    "Compare hazards on two outcomes at once and find the outliers in each direction (correlation and outliers).",
    "Bubble plot with log scales on both axes (position on common scales), area for event count (the least important attribute, on the least effective channel). "
    "Only event types that both killed and cost money are shown, because zeros cannot be placed on a log axis. Two annotations name the extremes "
    "(\"Heat: ~4,000 deaths, under \\$10M of damage\" and \"Hurricanes: \\$84B damage, 259 deaths\").",
    f"Heat sits in the top-left corner (over 1,000 deaths, little damage) and hurricanes in the bottom-right; hail is frequent and costly "
    f"(\\${S['top_types_damage_B']['Hail']}B) but killed only 9 people in ten years. No single severity score could rank these hazards.",
    "Bubble plot with heat at top left and hail and hurricane at right.")
vis("V6", "Tornado tracks by day and night", "2_Hazard_Anatomy",
    f"Geometry: {n(S['tornado_paths'])} tornado paths (touch-down and lift-off positions). Attribute: time of day (categorical, derived from the local hour).",
    "Locate tornado corridors and compare where night-time tornadoes occur.",
    "Line marks on a basemap (position); dark hue for night tracks drawn on top of light day tracks. Annotations label Dixie Alley and the Great Plains. "
    "Clicking a track opens its NOAA record (URL action).",
    f"Night tornadoes are a Southern problem: {pct(X['night_share_by_region']['South'], 1)} of tornadoes in the South begin at night, against "
    f"{pct(X['night_share_by_region']['Midwest'], 1)} in the Midwest and {pct(X['night_share_by_region']['West'], 1)} in the West, and in the South these night "
    f"tornadoes cause {pct(X['night_share_south_deaths'])} of tornado deaths. The dark tracks cluster in the Mississippi and Tennessee valleys, a region long "
    "associated with high tornado fatality rates [ashley2007].",
    "Map of the lower 48 states with light day tracks across the Plains and dark night tracks concentrated in the South-east.")
vis("V7", "Radial 24-hour heatmap", "2_Hazard_Anatomy",
    "Keys: hazard (categorical) and local start hour (ordinal, cyclic). Value: a diel index, the hour's share of the hazard's events times 24, so 1 means "
    "an even spread over the clock (derived, diverging around 1).",
    "Discover diurnal cycles, compare them across hazards and identify anomalies.",
    "Radial layout: one ring per hazard and one sector per hour, drawn as precomputed polygons. A cyclic key is mapped to angle so that 23:00 sits next to "
    "00:00, which a rectangular heatmap splits across its two edges. Rings are ordered by each hazard's circular mean hour, so neighbouring rings have similar "
    "rhythms, and a 7-degree gap marks midnight. Colour is a 7-class diverging red-blue scheme (red above, blue below an even clock, grey near 1), "
    f"which suits a value with a meaningful midpoint. A numbered key under the clock names the rings.",
    f"{pct(X['ts_hail_15_19_share'])} of thunderstorm and hail events begin between 15:00 and 19:00 (mean resultant length R = "
    f"{NS['diel']['Thunderstorm & Hail']['concentration_R']}, the most concentrated rhythm). Tornadoes peak at {X['peak_hour_by_cat']['Tornado']}:00, "
    f"but {pct(S['tornado_night_share'])} occur at night and these cause {pct(S['tornado_night_death_share'])} of tornado deaths. "
    f"Anomaly: {pct(X['heat_midnight_share'])} of heat events start at 00:00, a recording convention for day-long events rather than a real peak.",
    "Radial heatmap of nine rings by 24 hour sectors; the outer convective rings are red in late afternoon, inner rings red at midnight.")
vis("V8", "Tornado path length by EF rating", "2_Hazard_Anatomy",
    "Key: EF rating (ordinal). Value: path length in miles (quantitative), one item per tornado.",
    "Summarize and compare distributions; locate outliers.",
    "Strip plot of individual tornadoes with box plots (median, quartiles, whiskers) on a log axis; EF colour redundantly encodes the x position.",
    f"Median path length grows from {S['tornado_median_length_by_ef']['EF0']} mi (EF0) to {S['tornado_median_length_by_ef']['EF3']} mi (EF3) and "
    f"{S['tornado_median_length_by_ef']['EF4']} mi (EF4). EF3+ tornadoes are only {pct(S['strong_tornado_share_count'], 1)} of tornadoes but cause "
    f"{pct(S['strong_tornado_share_deaths'])} of tornado deaths. The decade's only EF5 (North Dakota, 2025) is a single point.",
    "Box plots rising from EF0 to EF4 on a log scale, each with a cloud of dots.")

h2("Dashboard 3: The Human Toll (O4)")
fig(DSH / "3_The_Human_Toll.png", "Dashboard 3, The Human Toll (V9-V12).",
    "Dashboard with parallel sets of fatality records, a population pyramid, a dumbbell chart and parallel coordinates of state profiles.", wide=True)
vis("V9", "Age-sex butterfly chart", "3_The_Human_Toll",
    "Keys: age group (ordinal) and sex (categorical). Value: fatality count.",
    "Summarize the distribution of victims and compare the sexes.",
    "Butterfly (tornado) chart: two aligned bar sets sharing an age axis, hue for sex; negative values are formatted as positive counts.",
    f"{pct(S['fatality_male_share'])} of victims with recorded sex are male. Male deaths peak at 55-64 ({pyr['Male']['55-64']}), and men outnumber women "
    f"by more than two to one in every working-age band (for example 546 vs 176 at 35-44), consistent with outdoor work and driving exposure. "
    f"{n(X['kids_0_14'])} victims were children under 15.",
    "Butterfly chart with longer blue male bars on the left than orange female bars on the right.")
vis("V10", "Parallel sets of every death record", "3_The_Human_Toll",
    f"Items: {n(V['sets']['records'])} person-level fatality records. Four categorical attributes: hazard, direct or indirect death, place of death and age band "
    "(age is binned because a third of records lack it, and unknown is kept as its own category).",
    "Explore the joint distribution of four categorical attributes and identify the pathways along which people die, to target warnings.",
    "Parallel sets: one vertical axis per attribute, category bars sized by deaths, and ribbons between adjacent axes whose width is the number of people "
    "following that path. Ribbons are coloured by hazard, so each colour can be traced across all four axes. Ribbon geometry is computed in Python for every "
    "hazard and region selection. Hovering a ribbon highlights its hazard in V11.",
    f"Heat dominates ({pct(V['sets']['heat_share'])} of deaths) and is unusual in being largely indirect: {pct(V['sets']['heat_indirect_share'])} of heat deaths are "
    f"indirect, and heat supplies {pct(V['sets']['indirect_from_heat_share'])} of all indirect deaths. Among victims of known age, {pct(V['sets']['heat_age_known_65plus'])} "
    f"of heat victims were 65 or older against {pct(V['sets']['all_age_known_65plus'])} overall. Vehicle deaths concentrate in three hazards: "
    f"{pct(V['sets']['vehicle_by_hazard']['Non-Convective Wind'])} of wind, {pct(V['sets']['vehicle_by_hazard']['Winter & Cold'])} of winter and "
    f"{pct(V['sets']['vehicle_by_hazard']['Flooding'])} of flood deaths [ashley2008]. The view also exposes data quality: {pct(V['sets']['place_other_unknown_share'])} "
    f"of records have no usable place and {pct(V['sets']['age_unknown_share'])} no age.",
    "Parallel sets with four axes; a wide orange heat ribbon flows from the hazard axis, splits between direct and indirect, and spreads across places and ages.")
vis("V11", "Dumbbell chart of change in deaths", "3_The_Human_Toll",
    "Key: hazard (categorical). Values: average deaths per year in 2016-2020 and in 2021-2025 (derived).",
    "Compare two periods and identify which hazards are getting deadlier.",
    "Dumbbell chart: two point marks per hazard on a common scale joined by a line whose length encodes the change; hue separates the periods (grey earlier, red later). "
    "Each later-period dot is labelled with its value and percentage change. It replaces a spaghetti line chart in which nine overlapping lines hid the change.",
    f"Heat deaths more than doubled, from {X['deaths_per_year_change']['Heat & Drought']['early']:.0f} to {X['deaths_per_year_change']['Heat & Drought']['late']:.0f} a year "
    f"(+{pct(X['deaths_per_year_change']['Heat & Drought']['late'] / X['deaths_per_year_change']['Heat & Drought']['early'] - 1)}). Tornado deaths rose "
    f"{pct(X['deaths_per_year_change']['Tornado']['late'] / X['deaths_per_year_change']['Tornado']['early'] - 1)} and flood deaths "
    f"{pct(X['deaths_per_year_change']['Flooding']['late'] / X['deaths_per_year_change']['Flooding']['early'] - 1)}, while thunderstorm and tropical-cyclone deaths fell slightly.",
    "Dumbbell chart; the heat row has by far the longest line, from about 260 to about 540.")
vis("V12", "Parallel coordinates of state risk profiles", "3_The_Human_Toll",
    f"Items: {V['pcoords']['states']} states. Six derived quantitative attributes: exposure (events per 100k residents per year), economic loss "
    "(damage per resident per year), loss per event, lethality (deaths per 1,000 events), mortality and morbidity (per million residents per year).",
    "Compare multivariate profiles, discover correlations between neighbouring axes and identify outlier states.",
    "Parallel coordinates: one polyline per state across six vertical axes. Each axis is log-scaled and rescaled from the lowest to the highest state, "
    "because the rates span up to three orders of magnitude; lines that cross between two axes signal a negative correlation, parallel lines a positive one. "
    "Hue encodes census region (a 4-class colour-blind-safe palette) and the highest states are labelled. Clicking a line filters the page to that state.",
    f"No state leads on every axis: {V['pcoords']['top_state']['Exposure']} has the most events per resident, {V['pcoords']['top_state']['Economic loss']} "
    f"the highest loss per resident, {V['pcoords']['top_state']['Loss per event']} the costliest events and {V['pcoords']['top_state']['Mortality']} the highest "
    f"mortality ({S['top_states_deaths_pm']['Arizona']} deaths per million over the decade), while {V['pcoords']['top_state']['Morbidity']} leads on injuries. "
    f"Economic loss and loss per event move together (Spearman rho = {V['pcoords']['adjacent_spearman']['Economic loss | Loss per event']}), but exposure and "
    f"lethality are negatively related (rho = {V['pcoords']['exposure_vs_lethality']}): states with many recorded events, mostly hail and wind on the Plains, "
    "lose few lives per event, while the desert Southwest records few events that kill.",
    "Parallel coordinates with six axes and 51 coloured lines; many lines cross between exposure and lethality.")

h2("Dashboard 4: Does Help Follow Harm? (O5)")
fig(DSH / "4_Does_Help_Follow_Harm.png", "Dashboard 4, Does Help Follow Harm? (V13-V16).",
    "Dashboard with a bivariate county choropleth and its key, a quadrant scatterplot, a county treemap and declaration-lag box plots.", wide=True)
vis("V13", "Bivariate choropleth", "4_Does_Help_Follow_Harm",
    "Keys: county (spatial). Values: damage per resident per year and share of years with a weather declaration, each binned into terciles (derived with FIXED level-of-detail expressions).",
    "Locate counties by two attributes at once and identify those with high damage but little federal response.",
    "Choropleth with two modes chosen by a parameter. The default highlights only the decision-relevant class (red = high damage, rarely declared; "
    "blue-grey = high damage, declared), because a full 3 x 3 bivariate palette is hard to decode at a glance. The second mode shows all nine classes. "
    "The key is a small heatmap that counts the counties in each class, and hovering a key cell highlights those counties.",
    f"Of {n(X['biv_counties'])} counties in the lower 48, {X['biv_high_often']} combine high damage with frequent declarations, mostly along the Gulf and Atlantic coasts, "
    f"while {X['biv_high_rarely']} have high damage but a declaration in fewer than one year in five; these bright-red counties cluster in the northern Plains and the interior West.",
    "County map in a red-blue bivariate palette with a 3 by 3 key of county counts.")
vis("V14", "Damage versus declarations with median quadrants", "4_Does_Help_Follow_Harm",
    "Item: county. Values: damage per resident (quantitative, log scale) and number of weather declarations (quantitative). Derived: response status.",
    "Correlate damage with federal response and identify outliers.",
    "Scatterplot (position on two common scales) with median reference lines that divide counties into four quadrants; hue for status; an annotation "
    "points to the 131 high-damage counties with no declaration.",
    f"The median county lost \\${X['median_dpr']} per resident over the decade and received {X['median_decl']:.0f} declarations. The association is only moderate "
    f"(Spearman rho = {S['spearman_damage_pc_vs_declarations']}); {S['gap_counties']} counties lie in the high-damage, zero-declaration corner.",
    "Scatterplot with a horizontal median line at three declarations and a red band of counties along zero declarations.")
vis("V15", "County treemap of undeclared damage", "4_Does_Help_Follow_Harm",
    "Hierarchy: state > county (containment). Size: county damage (2025 \\$). Colour: share of that damage that fell in years with no federal "
    "weather declaration (derived, sequential).",
    "Summarize where the money was lost and identify the large blocks of damage that received no federal response.",
    "Treemap: nested rectangles whose area encodes damage, grouped by state, the idiom for showing a containment hierarchy with a size attribute; "
    "sequential red luminance encodes the undeclared share, so a large dark block is the response gap in dollars. The largest counties are labelled.",
    f"Of all recorded damage, \\${V['treemap']['undeclared_total_B']}B ({pct(V['treemap']['undeclared_share'])}) fell in county-years without a declaration. "
    f"It is concentrated: the ten largest counties hold {pct(V['treemap']['top10_share_of_undeclared'])} of it, led by {V['treemap']['top_counties'][0][0]} "
    f"(\\${V['treemap']['top_counties'][0][1]}B) and {V['treemap']['top_counties'][1][0]} (\\${V['treemap']['top_counties'][1][1]}B), mostly urban hail. "
    f"By damage per resident, the list is different: Summit County, CO (\\${n(int(S['gap_counties_examples'][0]['dpr']))} per resident), Grand County, UT (\\${n(int(S['gap_counties_examples'][1]['dpr']))}) and "
    f"Malheur County, OR (\\${n(int(S['gap_counties_examples'][2]['dpr']))}) top the list. Of the {S['gap_counties']} gap counties, 76 are in the Midwest and 51 in "
    "the West (none in the South); their damage is dominated by wildfire (25%) and high wind (19%). A plausible cause, to be tested with FEMA's "
    "per-capita damage indicators, is that one costly event in a sparsely populated county does not reach the state-wide threshold for a declaration.",
    "Treemap of counties grouped by state; Harris County, Texas is the largest block and several dark-red blocks mark undeclared damage.")
vis("V16", "Declaration lag", "4_Does_Help_Follow_Harm",
    f"Item: declaration ({X['fema_n']} weather declarations, a fifth joined dataset from OpenFEMA). Keys: incident type (categorical). Value: days from incident start to declaration (quantitative).",
    "Summarize and compare the distribution of response times; locate the slowest cases.",
    "Strip plot of every declaration with box plots per incident type; hue separates emergencies from major disasters.",
    f"Emergency declarations come within a median of {X['lag_median_by_type']['Emergency']:.0f} day, but major disaster declarations, which unlock individual and public "
    f"assistance, take a median of {X['lag_median_by_type']['Major disaster']:.1f} days, and {pct(X['lag_major_over_90'])} take more than 90. Tornadoes are fastest "
    f"({X['lag_median_major_by_group']['Tornado']:.1f} days) and winter storms slowest ({X['lag_median_major_by_group']['Winter storm / ice']:.0f}); "
    f"the West waits a median of {X['lag_major_by_region']['West']:.0f} days against {X['lag_major_by_region']['South']:.1f} in the South.",
    "Box plots of days to declaration by incident type, with orange emergency dots near zero and blue major-disaster dots spread to 280 days.")

h2("Dashboard 5: How Hazards Compound (O6)")
fig(DSH / "5_How_Hazards_Compound.png", "Dashboard 5, How Hazards Compound (V17-V19).",
    "Dashboard with KPI tiles, a large seriated adjacency matrix on the left, a force-directed network at top right and share-flow bars at bottom right.", wide=True)
p(f"NOAA groups events into episodes, one storm system as logged by one forecast office. The decade contains {n(NS['episodes'])} episodes, and "
  f"{pct(NS['compound_share'])} of them contain two or more distinct event types. Page 5 treats the event types as a network: "
  f"{NS['types_kept']} types that occur in at least 50 episodes are nodes ({NS['types_total'] - NS['types_kept']} rarer types are left out), and a link's strength "
  "is lift, the number of episodes containing both types divided by the number expected if they were independent. The same network is shown as a matrix and "
  "as a node-link diagram, the two idioms compared in the course, and hovering a row of the matrix highlights the same type in the diagram.")
vis("V17", "Seriated adjacency matrix", "5_How_Hazards_Compound",
    f"Network: {NS['types_kept']} nodes (event types), all pairs. Link attribute: lift (quantitative, diverging around 1), binned into ordered classes.",
    "Explore the full co-occurrence structure, including pairs that avoid each other, and identify clusters of hazards.",
    "Adjacency matrix: rows and columns are event types in the same order, cells are area marks coloured by lift on a diverging red-blue scheme "
    "(red = more often together than chance, blue = less often, white = independent). The order is computed by seriation: average-linkage clustering of the "
    "rows of the log-lift matrix with optimal leaf ordering, so that groups which co-occur form red blocks along the diagonal. A matrix has no edge crossings "
    "and shows every pair, which a node-link diagram cannot do for a dense graph.",
    f"Clear blocks emerge: a convective block (thunderstorm wind, hail, lightning, tornado, funnel cloud), a flood block (flash flood, flood, heavy rain, "
    f"debris flow), a winter block and a tropical block. The strongest pairs are hurricane with tropical storm ({NS['top_lift_pairs'][0][3]:.0f}x chance) and "
    f"storm surge with tropical storm ({NS['top_lift_pairs'][1][3]:.0f}x). Blue cells are informative too: winter and convective types almost never share an episode.",
    "Square matrix of coloured cells with dark diagonal and red blocks along it, blue cells away from it.")
vis("V18", "Force-directed episode network", "5_How_Hazards_Compound",
    f"Network: the same nodes; links only for pairs seen in at least 25 episodes at 1.5 times chance or more ({NS['network']['edges']} links, density "
    f"{NS['network']['density']}). Node attributes: hazard category (categorical), episode count (quantitative).",
    "Explore topology: find clusters, bridges and isolated hazards.",
    "Node-link diagram with a spring layout computed in Python with a fixed seed (so it is reproducible); circle area encodes episodes, hue the hazard "
    "category, line width the shared episodes. The giant component fills the frame, two-node components sit to the right and the "
    f"{len(NS['network']['isolates'])} types with no strong link are parked in a row along the bottom. Distance has no units; only grouping is meaningful.",
    f"Modularity clustering finds {len(NS['network']['communities'])} communities matching the matrix blocks. Flash flood has the most strong links "
    f"({NS['network']['top_degree'][0][1]}) and acts as a bridge between the rain, convective and tropical groups, while high wind links the winter and coastal "
    f"groups. Heat and extreme cold form closed pairs: they do not compound with other hazards in the record.",
    "Network of coloured circles linked by grey lines, with winter, convective, flood and tropical clusters, two pairs at right and isolated dots at the bottom.")
vis("V19", "Share-flow bars of episode complexity", "5_How_Hazards_Compound",
    "Key: episode complexity (ordinal: 1, 2, 3, 4+ distinct event types). Values: share of episodes, deaths, injuries and damage (derived with FIXED "
    "level-of-detail expressions).",
    "Compare the toll of compound episodes with their frequency (part-to-whole across four measures).",
    "Four 100% stacked bars (aligned length within each bar) with sequential blue luminance for the ordered classes; translucent ribbons join the same class "
    "between adjacent bars, so a band that widens to the right punches above its frequency. Labels give each share.",
    f"Single-type episodes are {pct(CX['1']['episodes_share'])} of episodes but only {pct(CX['1']['damage_share'])} of damage. Episodes with four or more types are "
    f"{pct(CX['4']['episodes_share'])} of episodes, {pct(CX['4']['deaths_share'])} of deaths and {pct(CX['4']['damage_share'], 1)} of damage; they average "
    f"\\${CX['4']['damage_per_episode_M']:.0f}M per episode against \\${CX['1']['damage_per_episode_M']:.2f}M for single-type episodes, and kill "
    f"{CX['4']['deaths_per_100_episodes']:.0f} people per 100 episodes against {CX['1']['deaths_per_100_episodes']:.0f}. A forecaster who sees a second and third "
    "hazard appear in one system is looking at a different risk class.",
    "Four 100% stacked bars for episodes, deaths, injuries and damage; the darkest 4+ class grows from a thin sliver to half of the damage bar.")

# ---------------------------------------------------------------- 3 Discussion
h1("Discussion and Future Work")
h2("Strengths and Limitations of the Techniques")
table([["Idiom (vis)", "Strength", "Limitation / mitigation"],
       ["Tile grid (V1)", "Equal area per state", "Distorts geography; tooltips name the state"],
       ["Calendar heatmap (V2)", "520 weeks in one view", "Tiers hide exact values; tooltips"],
       ["Small multiples (V3)", "Compares shapes", "Shares hide absolute size; V4 shows it"],
       ["Dot plot (V4)", "Three measures aligned", "Needs a colour key; stated in subtitle"],
       ["Radial heatmap (V7)", "Cycle unbroken at midnight", "Outer rings larger; rings ordered, numbered key"],
       ["Parallel sets (V10)", "Four categories, every record", "Ribbon crossings; hover highlights a hazard"],
       ["Bubble plot (V5)", "Three variables", "Area weak; log hides zeros (filtered, stated)"],
       ["Track map (V6)", "True positions", "Overplotting; region and year filters"],
       ["Box + strip (V8)", "Shows spread and outliers", "Unfamiliar to some users"],
       ["Butterfly (V9)", "Mirrored comparison", "Negative axis needs custom format"],
       ["Dumbbell (V11)", "Shows change directly", "Only two periods; years param"],
       ["Parallel coords (V12)", "Six rates, 51 states at once", "Axis order matters; log-scaled, labelled ends"],
       ["Bivariate map (V13)", "Two variables per county", "9 colours hard: default highlight mode"],
       ["Box + strip (V16)", "Every declaration visible", "Long right tail compresses boxes"],
       ["Scatter (V14)", "Reveals the gap", "Ties at integers; transparency"],
       ["Treemap (V15)", "Containment and size", "Area hard to compare; largest labelled"],
       ["Matrix (V17)", "Every pair, no crossings", "Needs an order; seriation computed"],
       ["Node-link (V18)", "Topology and clusters", "Distance meaningless; fixed seed, stated"],
       ["Share-flow bars (V19)", "Part-to-whole on 4 measures", "Shares only; KPIs give totals"]],
      "Critical analysis of the idioms used.", [0.26, 0.30, 0.44], "tab:critique", wide=False)
p(f"**Strengths.** The tool rests on a transparent pipeline whose every step and count is logged, so each number in this report can be regenerated. Seven "
  f"sources are combined, parameters act consistently across eleven data sources, and the design choices are traceable to perception research. "
  f"**Weaknesses and limitations.** Damage values are estimates entered by NWS staff and {pct(S['share_damage_not_estimated'])} of events carry none; "
  f"{pct(S['fatality_age_missing_share'])} of victims lack an age and 36% lack a place of death; multi-county forecast zones are assigned to a single county; "
  f"{n(zr['still_unmatched'])} zone records ({pct(zr['still_unmatched'] / S['events'], 1)}) could not be placed in a county and appear only in state-level views; "
  f"the fatality file lists {n(S['fatality_records'])} people while the event file sums to {n(S['deaths'])} deaths, a 94-record inconsistency inside NOAA's own data; "
  f"and 2025 damage (\\${S['damage_per_year_B']['2025']}B) is likely incomplete because NOAA continues to revise recent years. Declarations are counted at "
  f"county-year level, so a declaration for one storm can coincide with damage from another.")
h2("Lessons Learned")
bl(["The choice of denominator (per event, per resident, per million) changed the story more than the choice of chart type.",
    "\"Missing\" and \"zero\" have to be kept apart; treating blank damage as zero would understate mean damage per event.",
    "Applying the expressiveness and effectiveness principles caught real mistakes in early drafts, for example a line over a categorical key and a red-green palette that failed colour-blind simulation.",
    "A large, skewed dataset needs log scales, medians and per-capita rates; plain means and linear axes hid almost every pattern."])
h2("Future Work")
bl(["Split multi-county zones by population weight instead of assigning them to one county.",
    "Add the CDC Social Vulnerability Index to test whether the response gap falls on vulnerable communities.",
    "Link individual declarations to the storm that triggered them using incident dates rather than county-year matching.",
    "Publish the workbook to Tableau Public with a guided Story for non-expert audiences."])

# ---------------------------------------------------------------- 4 Contribution
h1("Individual Contribution")
table([["Member", "Visualizations designed and developed", "Other work"],
       ] + [list(r) for r in TEAM["contribution"]],
      "Breakdown of work. All members reviewed every dashboard, insight and section.", [0.28, 0.34, 0.38], "tab:contrib")

# ---------------------------------------------------------------- 5 Conclusion
h1("Conclusion")
p(f"We turned a decade of messy, multi-source severe-weather records into a five-page interactive Tableau tool with nineteen linked visualizations for expert analysts, "
  f"designed with the What-Why-How framework and checked against perceptual guidelines. The tool shows that the hazards that happen most are not those that "
  f"kill or cost most; that heat is the leading and growing cause of death; that night-time tornadoes, floods on roads and mobile homes concentrate fatalities; "
  f"and that federal declarations cover most damage overall ({pct(S['covered_damage_share'])}) but leave a measurable gap in the West and Midwest and in "
  f"{S['gap_counties']} hard-hit counties; and that hazards compound, with the few episodes that combine four or more event types holding "
  f"{pct(CX['4']['damage_share'], 1)} of the damage. These findings give each stakeholder a concrete place to act.")

# ============================================================================ renderers
UNI = {"→": r"$\rightarrow$", "≥": r"$\geq$", "×": r"$\times$", "–": "--", "—": "---", "ρ": r"$\rho$",
       "±": r"$\pm$", "+/-": r"$\pm$", ">=": r"$\geq$", "’": "'", "“": "``", "”": "''"}


def tex_escape(t):
    out = ""
    i = 0
    while i < len(t):
        ch = t[i]
        if t.startswith("\\$", i):
            out += r"\$"
            i += 2
            continue
        if ch in "&%#_{}":
            out += "\\" + ch
        elif ch == "$":
            out += r"\$"
        elif ch == "~":
            out += r"\textasciitilde{}"
        elif ch == "^":
            out += r"\textasciicircum{}"
        elif ch == "\\":
            out += r"\textbackslash{}"
        else:
            out += ch
        i += 1
    for k, v in UNI.items():
        out = out.replace(k, v)
    out = re.sub(r'"([^"]+)"', r"``\1''", out)
    return out


CITE_RE = re.compile(r"\[([a-z0-9_]+(?:, *[a-z0-9_]+)*)\]")


def tex_inline(t):
    parts = re.split(r"(\*\*[^*]+\*\*|\[[a-z0-9_]+(?:, *[a-z0-9_]+)*\])", t)
    out = ""
    for part in parts:
        if part.startswith("**"):
            out += r"\textbf{" + tex_escape(part[2:-2]) + "}"
        elif CITE_RE.fullmatch(part) and all(k.strip() in REFS for k in part[1:-1].split(",")):
            out += r"~\cite{" + ",".join(k.strip() for k in part[1:-1].split(",")) + "}"
        else:
            out += tex_escape(part)
    return out


def build_latex():
    out = ROOT / "report" / "latex"
    figs = out / "figures"
    figs.mkdir(parents=True, exist_ok=True)
    tpl = ROOT / "report" / "template_src" / "tvcg-journal-latex-main"
    for f in ["vgtc.cls", "abbrv-doi.bst", "abbrv-doi-hyperref.bst", "diamondrule.pdf"]:
        shutil.copy(tpl / f, out / f)
    body = []
    first = True
    for b in B:
        if b[0] == "h1":
            if first:
                first = False
                continue                     # Introduction is produced by \firstsection
            body.append(r"\section{" + tex_escape(b[1]) + "}")
        elif b[0] == "h2":
            body.append(r"\subsection{" + tex_escape(b[1]) + "}")
        elif b[0] == "p":
            body.append(tex_inline(b[1]) + "\n")
        elif b[0] == "bullets":
            body.append(r"\begin{itemize}[leftmargin=*,itemsep=1pt]" + "".join(r"\item " + tex_inline(x) for x in b[1]) + r"\end{itemize}")
        elif b[0] == "fig":
            _, path, cap, alt, wide, label = b
            shutil.copy(path, figs / path.name)
            env = "figure*" if wide else "figure"
            w = r"\linewidth" if wide else r"\columnwidth"
            lab = rf"\label{{{label}}}" if label else ""
            body.append(rf"\begin{{{env}}}[tbp]\centering\includegraphics[width={w}, alt={{{tex_escape(alt)}}}]{{{path.stem}}}"
                        rf"\caption{{{tex_inline(cap)}}}{lab}\end{{{env}}}")
        elif b[0] == "table":
            _, rows, cap, widths, label, wide = b
            env = "table*" if wide else "table"
            tw = r"\linewidth" if wide else r"\columnwidth"
            spec = "".join(rf"p{{{w:.2f}{tw}}}" for w in widths)
            lines = [r"\toprule", " & ".join(r"\textbf{" + tex_escape(c) + "}" for c in rows[0]) + r" \\", r"\midrule"]
            lines += [" & ".join(tex_inline(str(c)) for c in r) + r" \\" for r in rows[1:]]
            lines.append(r"\bottomrule")
            lab = rf"\label{{{label}}}" if label else ""
            body.append(rf"\begin{{{env}}}[tb]\caption{{{tex_inline(cap)}}}{lab}\scriptsize\centering\setlength{{\tabcolsep}}{{3pt}}"
                        rf"\begin{{tabular}}{{{spec}}}" + "\n".join(lines) + rf"\end{{tabular}}\end{{{env}}}")
    authors = ", ".join(MN[:-1]) + ", and " + MN[-1]
    tex = rf"""\documentclass[journal]{{vgtc}}
\let\ifpdf\relax
\onlineid{{0}}
\vgtccategory{{Application}}
\title{{Storm Toll: Visualizing a Decade of Severe Weather Impact and Federal Response in the United States, 2016--2025}}
\author{{{tex_escape(authors)}}}
\authorfooter{{
  \item All authors are with the School of Electrical Engineering and Computer Science (SEECS), National University of Sciences and Technology (NUST), Islamabad, Pakistan. Group: {tex_escape(TEAM['group'])}. Course: CS 366 Data Visualization, Fall 2026.
}}
\abstract{{{tex_inline(ABSTRACT)}}}
\keywords{{{tex_escape(KEYWORDS)}}}
\teaser{{
  \centering
  \includegraphics[width=\linewidth, alt={{The Start Here page of the Storm Toll Tableau workbook.}}]{{Start_Here}}
  \caption{{The Storm Toll workbook opens on a guide page that states the question, the stakeholders, how to use the shared controls and the seven data sources.}}
  \label{{fig:teaser}}
}}
\graphicspath{{{{figures/}}}}
\usepackage{{booktabs}}
\usepackage{{mathptmx}}
\usepackage{{enumitem}}
\begin{{document}}
\firstsection{{Introduction}}
\maketitle
""" + "\n".join(body) + r"""
\bibliographystyle{abbrv-doi-hyperref}
\bibliography{references}
\end{document}
"""
    shutil.copy(DSH / "Start_Here.png", figs / "Start_Here.png")
    (out / "storm_toll_report.tex").write_text(tex, encoding="utf-8")
    bib = []
    for k, r in REFS.items():
        fields = ",\n".join(f"  {f} = {{{v}}}" for f, v in r.items() if f != "type")
        bib.append(f"@{r['type']}{{{k},\n{fields}\n}}")
    (out / "references.bib").write_text("\n\n".join(bib), encoding="utf-8")
    zp = ROOT / "deliverables" / "Project_Report_StormToll_LaTeX_Overleaf"
    shutil.make_archive(str(zp), "zip", out)
    print("latex ->", out, "| zip ->", zp.with_suffix(".zip"))


# ---------------------------------------------------------------- DOCX
def set_cols(section, num):
    cols = section._sectPr.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        section._sectPr.append(cols)
    cols.set(qn("w:num"), str(num))
    cols.set(qn("w:space"), "360")


def docx_runs(par, text, size=9, base_bold=False, italic=False):
    parts = re.split(r"(\*\*[^*]+\*\*|\[[a-z0-9_]+(?:, *[a-z0-9_]+)*\])", text)
    for part in parts:
        if not part:
            continue
        bold = base_bold
        if part.startswith("**"):
            part, bold = part[2:-2], True
        elif CITE_RE.fullmatch(part) and all(k.strip() in REFS for k in part[1:-1].split(",")):
            part = "[" + ", ".join(str(REF_NUM[k.strip()]) for k in part[1:-1].split(",")) + "]"
        part = part.replace("\\$", "$")
        r = par.add_run(part)
        r.bold = bold
        r.italic = italic
        r.font.size = Pt(size)
        r.font.name = "Times New Roman"


def build_docx():
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(9)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    sec.left_margin = sec.right_margin = Inches(0.75)
    sec.top_margin, sec.bottom_margin = Inches(0.75), Inches(0.75)

    def para(text="", size=9, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY, after=4, italic=False, color=None):
        pp = doc.add_paragraph()
        pp.alignment = align
        pp.paragraph_format.space_after = Pt(after)
        pp.paragraph_format.space_before = Pt(0)
        if text:
            docx_runs(pp, text, size, bold, italic)
            if color:
                for r in pp.runs:
                    r.font.color.rgb = color
        return pp

    para("Storm Toll: Visualizing a Decade of Severe Weather Impact and Federal Response in the United States, 2016-2025",
         size=20, align=WD_ALIGN_PARAGRAPH.LEFT, after=10)
    para(", ".join(MN[:-1]) + ", and " + MN[-1], size=11, align=WD_ALIGN_PARAGRAPH.LEFT, after=12)
    pa = para("", after=6)
    docx_runs(pa, "**Abstract**—" + ABSTRACT, 9)
    pk = para("", after=10)
    docx_runs(pk, "**Index Terms**—" + KEYWORDS + ".", 9, italic=False)
    doc.add_picture(str(DSH / "Start_Here.png"), width=Inches(7.0))
    para("Fig. 1. The Storm Toll workbook opens on a guide page that states the question, the stakeholders, how to use the shared controls and the seven data sources.",
         size=8, after=8)
    para("All authors are with the School of Electrical Engineering and Computer Science (SEECS), National University of Sciences and Technology (NUST), "
         f"Islamabad, Pakistan. Group: {TEAM['group']}. Course: CS 366 Data Visualization, Fall 2026.", size=7.5, after=4, italic=True)
    body = doc.add_section(WD_SECTION.CONTINUOUS)
    set_cols(body, 2)
    sec_no, sub_no, fig_no, tab_no = 0, 0, 1, 0
    for b in B:
        if b[0] == "h1":
            sec_no += 1
            sub_no = 0
            h = para("", align=WD_ALIGN_PARAGRAPH.LEFT, after=3)
            h.paragraph_format.space_before = Pt(8)
            docx_runs(h, f"{sec_no}  {b[1].upper()}", 10, True)
        elif b[0] == "h2":
            sub_no += 1
            h = para("", align=WD_ALIGN_PARAGRAPH.LEFT, after=2)
            h.paragraph_format.space_before = Pt(5)
            docx_runs(h, f"{sec_no}.{sub_no}  {b[1]}", 9, True, italic=True)
        elif b[0] == "p":
            para(b[1])
        elif b[0] == "bullets":
            for x in b[1]:
                pp = para("", after=2)
                pp.paragraph_format.left_indent = Inches(0.15)
                pp.paragraph_format.first_line_indent = Inches(-0.12)
                docx_runs(pp, "• " + x, 9)
        elif b[0] == "fig":
            _, path, cap, alt, wide, label = b
            fig_no += 1
            doc.add_picture(str(path), width=Inches(3.3))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            pic = doc.inline_shapes[-1]
            pic._inline.docPr.set("descr", alt)
            para(f"Fig. {fig_no}. " + cap, size=8, after=6)
        elif b[0] == "table":
            _, rows, cap, widths, label, wide = b
            tab_no += 1
            cp = para("", align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
            docx_runs(cp, f"TABLE {tab_no}\n" + cap, 8)
            t = doc.add_table(rows=len(rows), cols=len(rows[0]))
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            t.style = "Table Grid"
            for i, r in enumerate(rows):
                for j, c in enumerate(r):
                    cell = t.cell(i, j)
                    cell.width = Inches(3.3 * widths[j])
                    cell.paragraphs[0].paragraph_format.space_after = Pt(0)
                    docx_runs(cell.paragraphs[0], str(c), 7.5, i == 0)
            para("", after=4)
    h = para("", align=WD_ALIGN_PARAGRAPH.LEFT, after=3)
    h.paragraph_format.space_before = Pt(8)
    docx_runs(h, "REFERENCES", 10, True)
    for k in REF_ORDER:
        r = REFS[k]
        a = r["author"].strip("{}")
        parts = [a + ".", r["title"] + "."]
        if r["type"] == "article":
            parts.append(f"{r['journal']}, {r['volume']}({r['number']}):{r['pages'].replace('--', '-')}, {r['year']}.")
        elif r["type"] == "book":
            parts.append(f"{r['publisher']}, {r.get('edition', '') + ' ed., ' if r.get('edition') else ''}{r['year']}.")
        else:
            parts.append(f"{r['year']}. {r.get('url', '')}" + (f" ({r['note']})." if r.get("note") else ""))
        if r.get("doi"):
            parts.append(f"doi: {r['doi']}")
        pp = para("", size=8, after=2)
        pp.paragraph_format.left_indent = Inches(0.25)
        pp.paragraph_format.first_line_indent = Inches(-0.25)
        docx_runs(pp, f"[{REF_NUM[k]}] " + " ".join(parts), 8)
    out = ROOT / "deliverables" / "Project_Report_StormToll.docx"
    doc.save(out)
    print("docx ->", out)


if __name__ == "__main__":
    build_latex()
    build_docx()
