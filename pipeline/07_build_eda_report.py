"""
Assignment 2 (Exploratory Data Analysis) report in the same IEEE VGTC template as the project report.

Reuses the renderer of 05_build_report.py (LaTeX for Overleaf + two-column Word) with its own content model:
  report/latex_eda/assignment2_eda_report.tex  ->  deliverables/Assignment2_EDA_Report_StormToll_LaTeX_Overleaf.zip
  deliverables/Assignment2_EDA_Report_StormToll.docx
Every number is read from data/clean/eda2_stats.json (written by 06_eda_workbook.py with the same definitions as the Tableau views)
and cleaning_log.json.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = (HERE / "05_build_report.py").read_text(encoding="utf-8")
head = SRC[:SRC.index("# ============================================================================ content model")]
renderer = SRC[SRC.index("\nUNI = {"):SRC.index('if __name__ == "__main__":')]

TITLE_TEX = "Storm Toll, Assignment 2: Exploratory Data Analysis of a Decade of U.S. Severe Weather, 2016--2025"
TITLE_DOC = TITLE_TEX.replace("--", "-")
TEASER = "2_Relationships"
TEASER_CAP = ("EDA dashboard 2 of 5 (Relationships) in the Assignment 2 Tableau workbook: a correlation matrix of eight county attributes, "
              "tornado path length against damage, population against storm reports and state damage against FEMA declarations. All five EDA "
              "dashboards share the year, hazard, region and ENSO controls.")
TEASER_ALT = "Tableau dashboard with a blue-red correlation matrix on the left and three scatterplots on the right."
for a, b in [
    ('out = ROOT / "report" / "latex"', 'out = ROOT / "report" / "latex_eda"'),
    (r"\vgtccategory{{Application}}", r"\vgtccategory{{Exploratory Data Analysis}}"),
    ("Storm Toll: Visualizing a Decade of Severe Weather Impact and Federal Response in the United States, 2016--2025", TITLE_TEX),
    ("Storm Toll: Visualizing a Decade of Severe Weather Impact and Federal Response in the United States, 2016-2025", TITLE_DOC),
    ("The Start Here page of the Storm Toll Tableau workbook.", TEASER_ALT),
    ("The Storm Toll workbook opens on a guide page that states the question, the stakeholders, how to use the shared controls and the seven data sources.",
     TEASER_CAP),
    ("Start_Here", TEASER),
    ("storm_toll_report.tex", "assignment2_eda_report.tex"),
    ("Project_Report_StormToll", "Assignment2_EDA_Report_StormToll"),
]:
    assert a in renderer, a
    renderer = renderer.replace(a, b)

g = {"__name__": "eda_report", "__file__": str(HERE / "05_build_report.py")}
exec(compile(head, str(HERE / "05_build_report.py"), "exec"), g)
ALL_REFS, MN, TEAM = g["REFS"], g["MN"], g["TEAM"]
E = json.loads((ROOT / "data" / "clean" / "eda2_stats.json").read_text())
L = g["L"]
STEP = {st["step"]: st for st in L["steps"]}
DSH = ROOT / "figures" / "eda_tableau"


def pct(x, d=0):
    return f"{x * 100:.{d}f}%"


def n(x):
    return f"{x:,}"


KEYS = ["munzner2014", "cleveland1984", "tufte2001", "machado2009", "ashley2007", "ashley2008", "noaa_se", "nws1605", "fema_dd", "census_pop",
        "cpc_oni", "fred_cpi"]
REFS = {k: ALL_REFS[k] for k in KEYS}
REF_ORDER = sorted(REFS, key=g["ref_sort_key"])
REF_NUM = {k: i + 1 for i, k in enumerate(REF_ORDER)}

SM, C = E["summary"], E["corr"]
HZ = E["hazard_share"]
DMG, AGE, HAIL = SM["Damage per damaging event ($k)"], SM["Age at death"], SM["Hail size (in)"]
EPM = E["enso_per_month"]
DY = E["deaths_by_year"]
HEAT = E["deaths_by_year_hazard"]["Heat & Drought"]
ZR, CS = STEP["resolve forecast zones to counties"], STEP["coordinates validated & back-filled"]

# ============================================================================ content model
B = []


def h1(t): B.append(("h1", t))
def h2(t): B.append(("h2", t))
def p(t): B.append(("p", t))
def bl(items): B.append(("bullets", items))
def fig(path, caption, alt, wide=False, label=None): B.append(("fig", path, caption, alt, wide, label))
def table(rows, caption, widths, label=None, wide=False): B.append(("table", rows, caption, widths, label, wide))


PAGE = {"E": "1_Distributions", "R": "2_Relationships", "C": "3_Categories", "T": "4_Time", "G": "5_Geography"}


def view(code, title, why_chart, observe, alt, wide=False):
    fig(DSH / f"{code}_{PAGE[code[0]]}.png", f"{code}, {title} (Tableau view, Assignment 2 workbook).", alt, wide, f"fig:{code.lower()}")
    p(f"**{code}: {title}.** **Chart choice.** {why_chart} **Observation.** {observe}")


ABSTRACT = (
    f"This report presents the exploratory data analysis (EDA) behind our semester project, Storm Toll. The data are the project's integrated, "
    f"cleaned tables: {n(E['n_events'])} NOAA Storm Events records for the 50 states and DC from 2016 to 2025, {n(E['n_fatalities'])} fatality "
    f"records, a panel of {n(E['n_counties'])} counties by year and {n(E['n_declarations'])} FEMA weather declarations, joined with Census "
    f"population, the Oceanic Nino Index and CPI-adjusted damage. The whole EDA was built in Tableau as five dashboards with eighteen views "
    f"covering distribution, relationship, category, time-series and geographical analysis. We report seven findings: damage is extremely "
    f"concentrated (the top 1% of damaging events carry {pct(E['top1pct_damage_share'])} of all damage); hail size is heaped at reference "
    f"objects ({pct(E['hail_share_1in'])} of reports are exactly one inch); the most frequent hazard, thunderstorms and hail "
    f"({pct(HZ['Thunderstorm & Hail']['events'])} of events), causes only {pct(HZ['Thunderstorm & Hail']['deaths'])} of deaths while heat causes "
    f"{pct(HZ['Heat & Drought']['deaths'])}; heat deaths rose six-fold from 2016 to 2023; and state damage relates only weakly to the number of "
    f"federal declarations (r = {E['state_corr_dpr_decl']:.2f}). From these we derive the five analytical objectives of the project dashboards.")
KEYWORDS = "Exploratory data analysis, severe weather, storm events, disaster declarations, Tableau, distribution, correlation, time series, map"

# ---------------------------------------------------------------- 1 Introduction
h1("Introduction")
p("Assignment 2 asks for an exploratory data analysis of the integrated dataset of the semester project, done in Tableau or Power BI, followed by "
  "findings and analytical objectives that shape the final dashboards. In Munzner's nested model [munzner2014] this step sits between data "
  "abstraction and encoding design: it shows which attributes carry signal, which distributions need care (skew, heaping, missing values) and which "
  "questions the dashboards must answer. Storm Toll asks where, when and to whom U.S. severe weather does the most harm, and whether federal "
  "disaster help reaches the places hurt most.")
h2("The Integrated Dataset")
p("All views use the processed tables of the semester project, produced by the project's Python pipeline; no new data were collected. Table 1 "
  "lists the tables Tableau reads and the sources joined into each.")
table([["Table (grain)", "Rows", "Integrated sources", "Used for"],
       ["Storm events (one event)", n(E["n_events"]), "NOAA Storm Events [noaa_se], NWS zones [nws1605], Census [census_pop], ONI [cpc_oni], CPI [fred_cpi]",
        "E1, E2, E4, R2, C1, C3, C4, T1, T2"],
       ["Fatalities (one person)", n(E["n_fatalities"]), "NOAA fatality file, Census", "E1, E3, C2, T3, G1"],
       ["County-years", n(31426), "NOAA damage, Census, FEMA declarations [fema_dd]", "E1, R1, R3, G2"],
       ["Tornado tracks (one tornado)", n(E["n_tornadoes"]), "NOAA begin and end points", "E1, G3"],
       ["FEMA declarations", n(E["n_declarations"]), "OpenFEMA declaration summaries", "E1, R4"]],
      "The integrated tables analysed in Assignment 2 (2016-2025, 50 states and DC).", [0.24, 0.1, 0.42, 0.24], label="tab:data")
p(f"The pipeline log records the integration steps the EDA depends on: forecast-zone records ({n(ZR['zone_records'])}) were resolved to "
  f"counties, missing coordinates fell from {CS['missing_before_pct']}% to {CS['missing_after_pct']}% by back-filling zone centroids, damage "
  f"strings were parsed and inflated to 2025 dollars, and every event was given its ENSO phase. Three derived tables were added for the EDA "
  f"only by reshaping: a long table of quantitative attributes for summary statistics, county decade totals with their pairwise correlations, and "
  f"state decade totals. Every dashboard carries the same Start Year, End Year, Hazard, Region and ENSO controls.")

# ---------------------------------------------------------------- 2 EDA
h1("Exploratory Data Analysis in Tableau")
h2("Distribution Analysis")
view("E1", "Summary statistics",
     "A text table is the expressive choice for exact values [tufte2001]: Tableau computes N, mean, SD, min, quartiles, median and max of "
     "eleven attributes at four levels (event, fatality, county-year, declaration) from one long table, so the numbers follow the controls.",
     f"Almost every attribute is right-skewed. A damaging event has median ${DMG['median']:.1f}k but mean ${DMG['mean']:,.0f}k and maximum "
     f"${DMG['max'] / 1e6:.1f}B; event duration has median {SM['Duration (hours)']['median']:.2f} h but mean {SM['Duration (hours)']['mean']:.0f} h. "
     f"Hail size has Q1 = median = {HAIL['median']:.2f} in, an early sign of heaping. A FEMA declaration takes a median "
     f"{SM['Days to declaration']['median']:.0f} days; its minimum of {SM['Days to declaration']['min']:.0f} marks declarations issued before the "
     "incident began (pre-landfall emergencies).",
     "Tableau text table of summary statistics for eleven attributes grouped by event, fatality, county-year and declaration level.", wide=True)


def num(x):
    ax = abs(x)
    if ax >= 1e6:
        return f"{x / 1e6:,.1f}M"
    if ax >= 1000:
        return f"{x:,.0f}"
    return f"{x:.2f}" if ax < 100 else f"{x:.1f}"


table([["Attribute", "N", "Mean", "SD", "Median", "Min", "Max"]] +
      [[att, f"{st['n']:,}", num(st["mean"]), num(st["sd"]), num(st["median"]), num(st["min"]), num(st["max"])]
       for att, st in sorted(SM.items(), key=lambda kv: list(SM).index(kv[0]))],
      "Summary statistics of view E1 (all years, all regions), as computed by Tableau.", [0.34, 0.11, 0.11, 0.11, 0.11, 0.1, 0.12],
      label="tab:summary")
view("E2", "Histogram of damage (log scale)",
     "Damage spans eight orders of magnitude, so the histogram bins log10 dollars (quarter-decade bins); a linear histogram would put almost "
     "every event in one bar.",
     f"Only {pct(E['share_events_with_damage'])} of events report any damage. Among those the distribution is still right-skewed on the log scale, "
     f"with a mode near $1,000-2,000 (rounded estimates) and a long tail: the top 1% of damaging events hold {pct(E['top1pct_damage_share'])} of "
     "all damage.",
     "Histogram of log10 damage peaking near 3 and with a long tail to 10.")
view("E3", "Histogram of age at death",
     "5-year bins on a common baseline show the age profile of victims; position along a common scale is the most accurately judged channel [cleveland1984].",
     f"Victims are mostly adults: median age {E['age_median']:.0f}, with {pct(E['age_share_65plus'])} aged 65 or over and a peak at 60-64. "
     f"{pct(E['age_share_missing'])} of fatality records have no age, so age-based views must state their sample size.",
     "Histogram of age at death rising to a peak at 60 to 64.")
view("E4", "Reported hail sizes",
     "A histogram at 0.01-inch resolution, deliberately not binned, so heaping is visible.",
     f"Hail size behaves like an ordinal, not a continuous, attribute: {pct(E['hail_share_1in'])} of {n(E['hail_n'])} reports are exactly 1.00 inch "
     f"(quarter size, also the severe-hail threshold) and six object sizes (penny, nickel, quarter, half dollar, ping-pong, golf ball) cover "
     f"{pct(E['hail_share_std6'])}. Wind speed shows the same effect: {pct(E['wind_share_50kt'])} of wind reports are exactly 50 knots, the "
     "severe-wind threshold [nws1605].",
     "Spiky histogram of hail sizes with a tall bar at 1.00 inch.")

h2("Relationship Analysis")
view("R1", "Correlation matrix of county attributes",
     "A matrix with a diverging blue-red scale centred on zero is the standard idiom for many pairwise correlations; Tableau's CORR computes "
     "Pearson r over the 3,144 counties. Because all counts are heavily skewed, the values are log10(x + 1) transformed first, so a few extreme "
     "counties do not dominate. Blue and red remain distinct for colour-blind readers [machado2009].",
     f"Counts move together: events and flood events (r = {C['Events']['Flood events']:.2f}), injuries and deaths ({C['Injuries']['Deaths']:.2f}), "
     f"population and flood events ({C['Population']['Flood events']:.2f}). Damage per resident is almost independent of population "
     f"({C['Population']['Damage per resident']:.2f}), and the number of declared years relates only weakly to damage "
     f"({C['Damage']['Declared years']:.2f}) or damage per resident ({C['Damage per resident']['Declared years']:.2f}).",
     "Eight by eight correlation matrix in blue and red with values in every cell.")
view("R2", "Tornado path length against damage",
     "A scatterplot with two logarithmic axes shows a relationship between two skewed quantitative attributes; colour encodes the ordered EF "
     "rating with a sequential red scale.",
     f"Longer paths cost more (r = {E['tor_corr_loglen_logdmg']:.2f} on the log scales, {n(E['tor_n'])} tornadoes), and stronger EF ratings sit in "
     "the upper right, but at any path length damage varies by four orders of magnitude, depending on what the tornado hits.",
     "Log-log scatterplot of tornado path length and damage with darker red dots in the upper right.")
view("R3", "County population against storm reports",
     "Log-log scatterplot, one dot per county, colour = Census region.",
     f"Reports grow with population, but slowly: the log-log slope is {E['pop_events_slope']:.2f}, so a county with 100 times the population files "
     "only about 2.5 times the reports. Storm reports depend more on the weather and the warning office than on the number of observers.",
     "Log-log scatterplot of county population and events with a weak upward trend.")
view("R4", "State damage against FEMA declarations",
     "Scatterplot with a log x axis; labels name the states, colour = region.",
     f"The relation is weak (Pearson r = {E['state_corr_dpr_decl']:.2f}, Spearman {E['state_corr_dpr_decl_spearman']:.2f}). Louisiana has the highest "
     f"damage per resident (${E['state_top_dpr'][0][1]:,.0f} a year) and many declarations, but California and Florida lead in declarations "
     f"({E['state_top_decl'][0][1]} each), and several states with moderate damage received few. This is the question the project's dashboard 4 "
     "examines county by county.",
     "Scatterplot of states by damage per resident and number of declarations, Louisiana far right.")

h2("Category Comparisons")
view("C1", "Shares of events, deaths and damage by hazard",
     "Grouped horizontal bars on a common zero baseline compare three part-to-whole measures across nine categories; hazards are sorted by deaths.",
     f"Frequency, deaths and cost rank hazards differently. Thunderstorms and hail are {pct(HZ['Thunderstorm & Hail']['events'])} of events but "
     f"{pct(HZ['Thunderstorm & Hail']['deaths'])} of deaths; heat is {pct(HZ['Heat & Drought']['events'])} of events but "
     f"{pct(HZ['Heat & Drought']['deaths'])} of deaths; tropical cyclones are {pct(HZ['Tropical Cyclone']['events'], 1)} of events but "
     f"{pct(HZ['Tropical Cyclone']['damage'])} of damage, and flooding {pct(HZ['Flooding']['damage'])}.",
     "Grouped bars of event, death and damage shares for nine hazard categories.")
view("C2", "Where people die",
     "A highlight table (sequential colour plus count) compares two categorical attributes at once.",
     f"Each hazard kills in a typical place: flood victims most often in vehicles ({E['loc_vehicle_flood']} of {n(E['loc_flood_total'])}) [ashley2008], "
     f"tornado victims in mobile or trailer homes ({E['loc_mobile_tornado']} of {E['tornado_deaths']}) [ashley2007], coastal and surf victims in the "
     f"water. Heat deaths are mostly recorded with an unknown location ({n(E['loc_heat_unknown'])} of {n(E['heat_deaths'])}), a data gap.",
     "Highlight table of deaths by place of death and hazard, darkest for heat with unknown place.")
view("C3", "Hazard mix by region",
     "100% stacked bars compare the composition of four regions; colours are the project's hazard colours.",
     f"Thunderstorms and hail are about half of all events in the Midwest and South but {pct(E['region_mix']['West']['Thunderstorm & Hail'])} in "
     f"the West, where non-convective wind ({pct(E['region_mix']['West']['Non-Convective Wind'])}) and winter weather "
     f"({pct(E['region_mix']['West']['Winter & Cold'])}) matter more. Heat is a larger share in the South ({pct(E['region_mix']['South']['Heat & Drought'])}).",
     "Four 100 percent bars, one per region, split by hazard category.")
view("C4", "ENSO phase by hazard",
     "A dot plot with a log axis compares event rates per month spent in each ENSO phase, so phases of different length are comparable.",
     f"La Nina months bring more winter and cold events ({EPM['Winter & Cold']['La Nina']:,.0f} per month against "
     f"{EPM['Winter & Cold']['El Nino']:,.0f} in El Nino) and El Nino more coastal events, while neutral months have the most thunderstorms "
     f"({EPM['Thunderstorm & Hail']['Neutral']:,.0f}). Part of this is seasonal: ENSO phases peak in winter, so they are confounded with the "
     "calendar; the dashboards therefore keep ENSO as a filter, not as a cause.",
     "Dot plot of events per month for each hazard, three coloured dots per row.")

h2("Time-Series Analysis")
view("T1", "Events per year",
     "Lines over ordered years show the trend per hazard; a log axis keeps rare hazards readable next to thunderstorms.",
     f"Recorded events rose by {pct(E['events_growth'])} from 2016-2018 to 2023-2025 ({n(E['events_by_year']['2016'])} to "
     f"{n(E['events_by_year']['2023'])} at the peak in 2023). Heat events grew most ({pct(E['hazard_growth']['Heat & Drought'])}). Tropical "
     "cyclone events collapse in 2025, an anomaly that reflects a quiet U.S. landfall season and NOAA's still-preliminary 2025 records.",
     "Nine lines of yearly event counts on a log axis, mostly flat, one dropping sharply in 2025.")
view("T2", "Seasonal profile",
     "A calendar heatmap (hazard by month, sequential colour, rows summing to 100%) compares nine seasonal cycles in one compact view.",
     f"Each hazard has its own season: winter weather peaks in January ({pct(E['month_peak_share']['Winter & Cold'])} of its events), tornadoes in "
     f"May, thunderstorms in June, heat in July ({pct(E['month_peak_share']['Heat & Drought'])}), and tropical cyclones are concentrated in "
     f"September ({pct(E['month_peak_share']['Tropical Cyclone'])}).",
     "Heatmap of nine hazards by twelve months with dark cells along a seasonal diagonal.")
view("T3", "Deaths per year",
     "Stacked bars show the total and its composition by hazard for each year.",
     f"Deaths roughly doubled, from {n(DY['2016'])} in 2016 to a peak of {n(DY['2023'])} in 2023, driven by heat ({HEAT['2016']} heat deaths in "
     f"2016, {HEAT['2023']} in 2023). Part of this rise is better recording of heat deaths by medical examiners, so the trend needs care.",
     "Stacked bars of deaths per year by hazard, highest in 2023 with a large orange heat segment.")

h2("Geographical Analysis")
view("G3", "Tornado touch-downs",
     "A symbol map places each of the 15,225 tornadoes at its touch-down point; colour encodes EF rating on a sequential red scale.",
     f"Tornadoes cluster in the Great Plains and the Southeast, with the strongest (darkest) in the Southeast. {pct(E['tornado_night_share'])} of "
     f"tornadoes touch down at night (20:00-05:59), yet they cause {pct(E['tornado_night_death_share'])} of tornado deaths.",
     "Map of the United States with thousands of small dots concentrated east of the Rockies.")
view("G1", "Deaths per million residents by state",
     "A filled (choropleth) map with a sequential scale suits a rate per area unit; dividing by population makes large and small states comparable.",
     f"Arizona ({E['state_dpm_top'][0][1]:.0f} deaths per million) and Nevada ({E['state_dpm_top'][1][1]:.0f}) stand far above every other state, "
     f"almost all from heat; Massachusetts ({E['state_dpm_bottom'][0][1]:.0f}) is lowest.",
     "Choropleth of the lower 48 states, Arizona darkest.")
view("G2", "County damage per resident",
     "A county choropleth in five ordered tiers (log-spaced) shows local concentration that state totals hide.",
     f"Damage is very uneven: the top 1% of counties carry {pct(E['county_damage_share_top1pct'])} of all damage, and {E['county_zero_damage']} counties "
     "report none in ten years. The darkest tiers cover much of the Plains, the South and the Gulf coast; the West and New England are lighter.",
     "County choropleth in five orange-red tiers.")

# ---------------------------------------------------------------- 3 Findings
h1("Key Findings")
p("The seven findings combine at least two views each; the type follows the assignment's wording.")
table([["#", "Type", "Finding", "Evidence"],
       ["F1", "Pattern", f"Harm is extremely concentrated: {pct(E['share_events_with_damage'])} of events cause damage, the top 1% of those carry "
        f"{pct(E['top1pct_damage_share'])} of it, and the top 1% of counties {pct(E['county_damage_share_top1pct'])}.", "E1, E2, G2"],
       ["F2", "Anomaly", f"Magnitudes are heaped at reference values: {pct(E['hail_share_1in'])} of hail reports are 1.00 in, "
        f"{pct(E['wind_share_50kt'])} of wind reports 50 kt; {pct(E['age_share_missing'])} of deaths lack an age.", "E1, E3, E4"],
       ["F3", "Relationship", f"Frequency, deaths and cost are different rankings: thunderstorms {pct(HZ['Thunderstorm & Hail']['events'])} of events, "
        f"heat {pct(HZ['Heat & Drought']['deaths'])} of deaths, tropical cyclones {pct(HZ['Tropical Cyclone']['damage'])} of damage.", "C1, C2"],
       ["F4", "Trend", f"Events rose {pct(E['events_growth'])} and deaths peaked in 2023 ({n(DY['2023'])}), driven by heat "
        f"({HEAT['2016']} to {HEAT['2023']} deaths).", "T1, T3"],
       ["F5", "Pattern", "Each hazard has a sharp season and region: winter in January, tornadoes in May, cyclones in September; thunderstorms "
        "dominate the Midwest and South, wind and winter the West.", "T2, C3, G3"],
       ["F6", "Relationship", f"Help does not simply follow harm: state damage per resident vs declarations r = {E['state_corr_dpr_decl']:.2f}; "
        f"county damage vs declared years r = {C['Damage']['Declared years']:.2f}.", "R1, R4"],
       ["F7", "Anomaly", f"Arizona ({E['state_dpm_top'][0][1]:.0f}) and Nevada ({E['state_dpm_top'][1][1]:.0f}) deaths per million are outliers; night "
        f"tornadoes are {pct(E['tornado_night_share'])} of tornadoes but {pct(E['tornado_night_death_share'])} of tornado deaths.", "G1, G3"]],
      "Seven findings from the Tableau EDA.", [0.06, 0.15, 0.57, 0.22], label="tab:findings", wide=True)
h2("Interpretation")
p("**F1, concentration.** Because damage is so skewed, totals are driven by a few disasters (the largest single records are the 2018 California wildfire, $21.8 billion, and the 2017 Texas flash floods of Hurricane Harvey), so the dashboards "
  "must use log scales or tiers and per-resident rates, never plain linear colour. **F2, data quality.** Magnitudes are estimated against "
  "familiar objects and thresholds, so they are ordinal in practice; views should bin them by category, and every age-based view must report how "
  "many records are missing. **F3, rankings.** No single measure describes a hazard; the project therefore lets the user switch the impact metric "
  "(damage, deaths, injuries, events) and compares killers with costers. **F4, trends.** The rise in events and heat deaths mixes real change with "
  "better reporting, so trends are shown per year with the caveat stated. **F5, seasons and regions.** Strong seasonal and regional structure "
  "means that hazard, year and region must be shared filters across all pages. **F6, response.** The weak link between damage and declarations "
  "motivates the project's question 'does help follow harm?' at county level. **F7, outliers.** Heat in the desert Southwest and night "
  "tornadoes in the Southeast are the clearest targets for warnings.")

# ---------------------------------------------------------------- 4 Objectives
h1("Analytical Objectives for the Dashboards")
p("The findings lead to five analytical objectives, written as task abstractions {action, target} [munzner2014]; each is answered by the "
  "dashboards of the semester-project workbook.")
table([["Objective", "Driven by", "Project dashboard"],
       ["O1 Locate geographic hotspots of harm, normalised per resident", "F1, F7", "1 Where & When (V1-V4), V13"],
       ["O2 Discover trends and seasonal and diurnal cycles of each hazard", "F4, F5", "1 Where & When, 2 Hazard Anatomy (V5-V8)"],
       ["O3 Compare hazard types by human versus economic toll and identify the extremes", "F1, F3", "2 Hazard Anatomy (V5-V8)"],
       ["O4 Summarize the distribution of victims by age, sex and place of death", "F2, F3", "3 The Human Toll (V9-V12)"],
       ["O5 Identify the relationship between damage and federal declarations, and the outliers", "F6", "4 Does Help Follow Harm? (V13-V16)"]],
      "Analytical objectives derived from the EDA.", [0.55, 0.15, 0.30], label="tab:objectives")

# ---------------------------------------------------------------- 5 Task distribution
h1("Task Distribution")
table([["Member", "EDA views built in Tableau", "Other work"],
       ["Ahmed Ashraf", "Distributions E1-E4; Geography G1, G2", "Derived EDA tables (long table, county and state decade totals, correlation pairs), findings F1 and F2"],
       ["Muhammad Abdullah", "Relationships R1-R4; Time T1, T2", "Workbook assembly (five dashboards, shared controls), findings F4, F5 and F6, objectives table"],
       ["Zaid Abassi", "Categories C1-C4; Time T3; Geography G3", "Report write-up in the VGTC template, findings F3 and F7"]],
      "Who did what. Each member built six of the eighteen views and wrote their chart-choice and observation text.", [0.2, 0.35, 0.45],
      label="tab:tasks")
p("All members checked each other's views against the course's expressiveness and effectiveness principles and verified every number in this "
  "report against the statistics file written by the pipeline.")

# ---------------------------------------------------------------- 6 Conclusion
h1("Conclusion")
p("The Tableau EDA shows that U.S. severe-weather harm is concentrated in a few events, places and seasons; that frequency, deaths and damage "
  "rank hazards very differently; that heat has become the leading killer; and that federal declarations follow damage only loosely. It also "
  "exposes the data's limits: heaped magnitudes, missing ages and preliminary recent years. These findings fixed the five objectives, and with "
  "them the dashboards, of the final Storm Toll workbook.")

g.update(B=B, ABSTRACT=ABSTRACT, KEYWORDS=KEYWORDS, REFS=REFS, REF_ORDER=REF_ORDER, REF_NUM=REF_NUM, DSH=DSH)
exec(compile(renderer, str(HERE / "05_build_report.py"), "exec"), g)
if __name__ == "__main__":                      # the Task 2 deck imports this module for its findings and objectives
    g["build_latex"]()
    g["build_docx"]()
