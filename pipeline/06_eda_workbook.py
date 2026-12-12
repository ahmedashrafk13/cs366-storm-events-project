"""
Assignment 2 (Exploratory Data Analysis) workbook, built in Tableau from the integrated project tables.

  deliverables/Assignment2_EDA_StormToll.twbx   five EDA dashboards, 18 views:
     1 Distributions     E1 summary statistics, E2 damage histogram (log), E3 age at death, E4 reported hail sizes
     2 Relationships     R1 county correlation matrix, R2 tornado path vs damage, R3 population vs reports, R4 state damage vs declarations
     3 Categories        C1 events/deaths/damage share by hazard, C2 where people die, C3 hazard mix by region, C4 ENSO phase
     4 Time              T1 events per year, T2 seasonal profile, T3 deaths per year
     5 Geography         G1 deaths per million by state, G2 county damage per resident, G3 tornado touch-downs
  data/clean/eda2_stats.json                     every number quoted in the Assignment 2 report

The datasources, parameters and helpers are shared with 03_build_workbook.py (its set-up section is executed here, against the
extended builder twb_builder_eda.py), so the EDA uses exactly the same cleaned, joined tables as the dashboards.
Usage: python pipeline/06_eda_workbook.py ["Dashboard name to open on" ["output name"]]
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import twb_builder_eda as twb_builder  # noqa: E402

sys.modules["twb_builder"] = twb_builder        # the executed set-up imports "twb_builder"
SRC = (HERE / "03_build_workbook.py").read_text(encoding="utf-8")
_argv = sys.argv[:]
sys.argv = [sys.argv[0]]
setup = SRC[:SRC.index("# D1  WHERE & WHEN")].rsplit("\n", 2)[0]
helpers = SRC[SRC.index("W, H = 1600, 860"):SRC.index("dashboards = []")]
exec(compile(setup + "\n" + helpers, str(HERE / "03_build_workbook.py"), "exec"))
sys.argv = _argv
sheets.clear()  # noqa: F821
from twb_builder_eda import Col, Dash, DataSource, F, Pane, Sheet, gen_lat, gen_lon, package, run, workbook_xml  # noqa: E402,F811

ACTIVE = sys.argv[1] if len(sys.argv) > 1 else "1 Distributions"
OUTNAME = sys.argv[2] if len(sys.argv) > 2 else "Assignment2_EDA_StormToll"
TAB = CLEAN  # noqa: F821

# no grey data marks in the EDA workbook
HAZ_COLORS["Non-Convective Wind"] = "#6a3d9a"  # noqa: F821
EF_COLORS["EF-Unknown"] = "#c2a5cf"  # noqa: F821
EVENTS_C, DEATHS_C, DAMAGE_C = "#2a6f97", "#b3262d", "#E69F00"
ENSO_COLORS = {"El Nino": "#b2182b", "La Nina": "#2166ac", "Neutral": "#e9b949"}
twb_builder.CUSTOM_PALETTES.update({
    "Storm heat": ("ordered-sequential", ["#fff4dc", "#fdd49e", "#fc8d59", "#d7301f", "#7f0000"]),
    "Correlation": ("ordered-diverging", ["#b2182b", "#e7a59c", "#f7f7f5", "#9ec3e0", "#2166ac"]),
})

# ============================================================================ extra EDA tables (reshaping + decade totals only)
EV = pd.read_csv(CLEAN / "storm_events_tableau.csv", low_memory=False,  # noqa: F821
                 usecols=["Event ID", "Year", "Month", "Region", "State", "Hazard Category", "Event Type", "Total Damage", "Duration Hours",
                          "Magnitude", "Magnitude Unit", "Tornado Rating", "Tornado Length (mi)", "Deaths", "Injuries", "Hour (local)",
                          "ENSO Phase", "State Population (avg)"])
FA = pd.read_csv(CLEAN / "storm_fatalities.csv")  # noqa: F821
CY = pd.read_csv(CLEAN / "county_year_panel.csv", dtype={"County FIPS": str})  # noqa: F821
TR = pd.read_csv(CLEAN / "tornado_tracks.csv")  # noqa: F821
FM = pd.read_csv(CLEAN / "fema_declarations.csv")  # noqa: F821
TR0 = TR[TR.Point == 0]

g = CY.groupby(["County FIPS", "County Label", "State", "Region"])
CD = pd.DataFrame({
    "Population": g.Population.mean(), "Events": g.Events.sum(), "Flood events": g["Flood Events"].sum(), "Deaths": g.Deaths.sum(),
    "Injuries": g.Injuries.sum(), "Damage": g["Total Damage"].sum(), "Declared years": g["Federal Declarations"].apply(lambda s: (s > 0).sum()),
}).reset_index()
CD["Damage per resident"] = CD.Damage / CD.Population
CD["Events per 1k residents"] = CD.Events / CD.Population * 1000
CD.to_csv(TAB / "eda_county_decade.csv", index=False)
CORR_ATTRS = ["Population", "Events", "Flood events", "Injuries", "Deaths", "Damage", "Damage per resident", "Declared years"]
LOGC = CD[CORR_ATTRS].apply(lambda s: np.log10(s.clip(lower=0) + 1))
pairs = [pd.DataFrame({"County FIPS": CD["County FIPS"], "Region": CD.Region, "Attribute A": a, "Attribute B": b, "Order A": i, "Order B": j,
                       "Value A": LOGC[a], "Value B": LOGC[b]})
         for i, a in enumerate(CORR_ATTRS) for j, b in enumerate(CORR_ATTRS)]
pd.concat(pairs).to_csv(TAB / "eda_corr_pairs.csv", index=False)

gs = CY.groupby(["State", "State Abbr", "Region"])
SD = pd.DataFrame({"Population": gs.Population.sum() / gs.Year.nunique(), "Damage": gs["Total Damage"].sum(),
                   "Years": gs.Year.nunique()}).reset_index()
SD["Damage per resident per year"] = SD.Damage / SD.Population / SD.Years
SD = SD.merge(FM.groupby("State Abbr").size().rename("FEMA declarations").reset_index(), on="State Abbr", how="left").fillna({"FEMA declarations": 0})
SD.to_csv(TAB / "eda_state_decade.csv", index=False)

dmg = EV[EV["Total Damage"] > 0]
LONG_SPEC = [  # (level, attribute, frame, value column, hazard column or None)
    ("Event", "Damage per damaging event ($k)", dmg.assign(v=dmg["Total Damage"] / 1000), "v", "Hazard Category"),
    ("Event", "Duration (hours)", EV, "Duration Hours", "Hazard Category"),
    ("Event", "Hail size (in)", EV[EV["Magnitude Unit"] == "inches (hail)"], "Magnitude", "Hazard Category"),
    ("Event", "Wind speed (kt)", EV[EV["Magnitude Unit"] == "knots (wind)"], "Magnitude", "Hazard Category"),
    ("Event", "Tornado path length (mi)", TR0, "Tornado Length (mi)", None),
    ("Event", "Tornado path width (yd)", TR0, "Tornado Width (yd)", None),
    ("Fatality", "Age at death", FA, "Age", "Hazard Category"),
    ("County-year", "Events", CY, "Events", None),
    ("County-year", "Damage per resident ($)", CY.assign(v=CY["Total Damage"] / CY.Population), "v", None),
    ("Declaration", "Days to declaration", FM, "Days to Declaration", None),
    ("Declaration", "Counties per declaration", FM, "Counties", None),
]
long = pd.concat([pd.DataFrame({"Level": lvl, "Attribute": att, "Order": k, "Year": fr.Year.values, "Region": fr.Region.values,
                                "Hazard Category": fr[hz].values if hz else ("Tornado" if fr is TR0 else ""), "value": fr[c].values})
                  for k, (lvl, att, fr, c, hz) in enumerate(LONG_SPEC)])
long = long[np.isfinite(long.value)]
long.to_csv(TAB / "eda_long.csv", index=False)


# ============================================================================ numbers for the report (same definitions as the views)
def r(x, d=3):
    return round(float(x), d)


summ = {att: {"n": int(v.size), "mean": r(v.mean()), "median": r(v.median()), "sd": r(v.std()), "min": r(v.min()), "q1": r(v.quantile(.25)),
              "q3": r(v.quantile(.75)), "max": r(v.max()), "skew": r(v.skew())} for att, v in long.groupby("Attribute").value}
corr = LOGC.corr()
hz = EV.groupby("Hazard Category").agg(events=("Event ID", "size"), deaths=("Deaths", "sum"), damage=("Total Damage", "sum"))
hz_share = (hz / hz.sum()).round(3)
hail = EV.loc[EV["Magnitude Unit"] == "inches (hail)", "Magnitude"].round(2)
wind = EV.loc[EV["Magnitude Unit"] == "knots (wind)", "Magnitude"]
loc = FA.pivot_table(index="Location Group", columns="Hazard Category", values="Fatality ID", aggfunc="count", fill_value=0)
reg_mix = EV.groupby("Region")["Hazard Category"].value_counts(normalize=True).unstack().round(3)
mk = EV.assign(k=EV.Year.astype(str) + "-" + EV.Month.astype(str))
months = mk.groupby("ENSO Phase").k.nunique()
enso = (mk.groupby(["Hazard Category", "ENSO Phase"]).size() / months).unstack().round(1)
yr = EV.groupby("Year").size()
yr_h = EV.groupby(["Hazard Category", "Year"]).size().unstack()
mon_share = EV.groupby(["Hazard Category", "Month"]).size().unstack().apply(lambda s: s / s.sum(), axis=1)
dy = FA.groupby(["Year", "Hazard Category"]).size().unstack(fill_value=0)
st_dpm = FA.groupby("State").size() / FA.groupby("State")["State Population (avg)"].mean() * 1e6
cd_pos = CD[CD.Damage > 0]
fit = np.polyfit(np.log10(CD.Population), np.log10(CD.Events + 1), 1)
tor = EV[(EV["Hazard Category"] == "Tornado") & (EV["Total Damage"] > 0) & (EV["Tornado Length (mi)"] > 0)]
xs = SD[["Damage per resident per year", "FEMA declarations"]]
night = TR0.assign(n=(TR0["Hour (local)"] >= 20) | (TR0["Hour (local)"] < 6))
S2 = {
    "summary": summ,
    "n_events": int(len(EV)), "n_fatalities": int(len(FA)), "n_fatalities_with_age": int(FA.Age.notna().sum()), "n_counties": int(len(CD)),
    "n_states": int(SD.State.nunique()), "n_declarations": int(len(FM)), "n_tornadoes": int(len(TR0)),
    "share_events_with_damage": r((EV["Total Damage"] > 0).mean()), "share_events_with_death": r((EV.Deaths > 0).mean(), 4),
    "top1pct_damage_share": r(dmg["Total Damage"].nlargest(int(len(dmg) * 0.01)).sum() / dmg["Total Damage"].sum()),
    "damage_median_k": r(dmg["Total Damage"].median() / 1000, 1), "damage_mean_k": r(dmg["Total Damage"].mean() / 1000, 1),
    "hail_top": {str(k): int(v) for k, v in hail.value_counts().head(6).items()}, "hail_n": int(hail.size),
    "hail_share_1in": r((hail == 1.0).mean()), "hail_share_std6": r(hail.isin([0.75, 0.88, 1.0, 1.25, 1.5, 1.75]).mean()),
    "wind_share_50kt": r((wind == 50).mean()), "wind_n": int(wind.size),
    "age_median": r(FA.Age.median(), 1), "age_share_65plus": r((FA.Age >= 65).sum() / FA.Age.notna().sum()),
    "age_share_missing": r(FA.Age.isna().mean()),
    "corr": {a: {b: r(corr.loc[a, b]) for b in CORR_ATTRS} for a in CORR_ATTRS},
    "pop_events_slope": r(fit[0], 2),
    "tor_corr_loglen_logdmg": r(np.corrcoef(np.log10(tor["Tornado Length (mi)"]), np.log10(tor["Total Damage"]))[0, 1]),
    "tor_n": int(len(tor)),
    "state_corr_dpr_decl": r(xs.corr().iloc[0, 1]), "state_corr_dpr_decl_spearman": r(xs.corr("spearman").iloc[0, 1]),
    "state_top_dpr": SD.nlargest(3, "Damage per resident per year")[["State", "Damage per resident per year"]].round(0).values.tolist(),
    "state_top_decl": SD.nlargest(3, "FEMA declarations")[["State", "FEMA declarations"]].values.tolist(),
    "hazard_share": {h: {k: float(v) for k, v in row.items()} for h, row in hz_share.iterrows()},
    "loc_top": {c: loc[c].idxmax() for c in loc.columns}, "loc_vehicle_flood": int(loc.loc["In a vehicle", "Flooding"]),
    "loc_mobile_tornado": int(loc.loc["Mobile / trailer home", "Tornado"]), "tornado_deaths": int(loc["Tornado"].sum()),
    "loc_flood_total": int(loc["Flooding"].sum()), "loc_heat_unknown": int(loc.loc["Other / unknown", "Heat & Drought"]),
    "heat_deaths": int(loc["Heat & Drought"].sum()),
    "region_mix": {k: {h: float(v) for h, v in row.items()} for k, row in reg_mix.iterrows()},
    "enso_months": {k: int(v) for k, v in months.items()},
    "enso_per_month": {h: {k: float(v) for k, v in row.items()} for h, row in enso.iterrows()},
    "events_by_year": {int(k): int(v) for k, v in yr.items()},
    "events_growth": r(yr.loc[2023:2025].mean() / yr.loc[2016:2018].mean() - 1),
    "hazard_growth": {h: r(row.loc[2023:2025].mean() / row.loc[2016:2018].mean() - 1) for h, row in yr_h.iterrows()},
    "month_peak": {h: int(row.idxmax()) for h, row in mon_share.iterrows()},
    "month_peak_share": {h: r(row.max()) for h, row in mon_share.iterrows()},
    "deaths_by_year": {int(y): int(v) for y, v in dy.sum(axis=1).items()},
    "deaths_by_year_hazard": {h: {int(y): int(v) for y, v in col.items()} for h, col in dy.items()},
    "state_dpm_top": [[s, r(v, 1)] for s, v in st_dpm.nlargest(4).items()], "state_dpm_bottom": [[s, r(v, 1)] for s, v in st_dpm.nsmallest(3).items()],
    "county_damage_share_top1pct": r(cd_pos.Damage.nlargest(int(len(CD) * 0.01)).sum() / CD.Damage.sum()),
    "county_zero_damage": int((CD.Damage == 0).sum()),
    "tornado_ef_counts": {k: int(v) for k, v in TR0["Tornado Rating"].value_counts().items()},
    "tornado_night_share": r(night.n.mean()), "tornado_night_death_share": r(night.loc[night.n, "Deaths"].sum() / night.Deaths.sum()),
    "tornado_by_region": {k: int(v) for k, v in TR0.Region.value_counts().items()},
}
(CLEAN / "eda2_stats.json").write_text(json.dumps(S2, indent=1), encoding="utf-8")  # noqa: F821

# ============================================================================ datasources for the new tables
LGF = f"[Year] >= {PS} AND [Year] <= {PE} AND ({PR} = \"All\" OR [Region] = {PR})"  # noqa: F821
el = DataSource("federated.edalong", "EDA long table: one row per (unit, attribute) for events, deaths, county-years, declarations",
                "eda_long.csv", read_cols("eda_long.csv", str_cols=["Hazard Category"]))  # noqa: F821
dimify(el, ["Order", "Year"])  # noqa: F821
EL = lambda c, d="none", t="nk": F(el.name, c, d, t)  # noqa: E731
el.add(Col("League Filter", "boolean", in_csv=False, caption="EDA filter",
           formula=LGF + f" AND ({PH} = \"All\" OR [Hazard Category] = {PH} OR ISNULL([Hazard Category]) OR [Hazard Category] = \"\")"))  # noqa: F821
for cap, nm, fml, f_ in [("1 N", "N", "COUNT([value])", "*#,##0"), ("2 Mean", "Mean", "AVG([value])", "*#,##0.00"),
                         ("3 SD", "SD", "STDEV([value])", "*#,##0.00"), ("4 Min", "Min", "MIN([value])", "*#,##0.00"),
                         ("5 Q1", "Q1", "PERCENTILE([value], 0.25)", "*#,##0.00"), ("6 Median", "Median", "MEDIAN([value])", "*#,##0.00"),
                         ("7 Q3", "Q3", "PERCENTILE([value], 0.75)", "*#,##0.00"), ("8 Max", "Max", "MAX([value])", "*#,##0.00")]:
    el.add(Col(nm, "real", "measure", "quantitative", in_csv=False, fmt=f_, caption=cap, formula=fml))

cd = DataSource("federated.countydecade", "County-decade table: 3,144 counties, 2016-2025 totals of the county-year panel",
                "eda_county_decade.csv", read_cols("eda_county_decade.csv", str_cols=["County FIPS"]))  # noqa: F821
CDF = lambda c, d="none", t="nk": F(cd.name, c, d, t)  # noqa: E731
cd.add(Col("Region Filter", "boolean", in_csv=False, formula=f"({PR} = \"All\" OR [Region] = {PR})"),  # noqa: F821
       Col("Has Events", "boolean", in_csv=False, formula="[Events] > 0"))
cd.palettes = [(CDF("Region").inst, REGION_COLORS)]  # noqa: F821
for c_ in ["Population", "Events"]:
    cd.cols[c_].fmt = "n#,##0"

cp = DataSource("federated.corrpairs", "Correlation pairs: every pair of county attributes (log10(x+1)) for every county",
                "eda_corr_pairs.csv", read_cols("eda_corr_pairs.csv", str_cols=["County FIPS"]))  # noqa: F821
dimify(cp, ["Order A", "Order B"])  # noqa: F821
CPF = lambda c, d="none", t="nk": F(cp.name, c, d, t)  # noqa: E731
cp.add(Col("Region Filter", "boolean", in_csv=False, formula=f"({PR} = \"All\" OR [Region] = {PR})"),  # noqa: F821
       Col("Pearson r", "real", "measure", "quantitative", in_csv=False, fmt="*+0.00;-0.00", caption="Pearson r (log10 values)",
           formula="CORR([Value A], [Value B])"))

sd = DataSource("federated.statedecade", "State-decade table: damage per resident per year and FEMA weather declarations",
                "eda_state_decade.csv", read_cols("eda_state_decade.csv"))  # noqa: F821
SDF = lambda c, d="none", t="nk": F(sd.name, c, d, t)  # noqa: E731
sd.add(Col("Region Filter", "boolean", in_csv=False, formula=f"({PR} = \"All\" OR [Region] = {PR})"))  # noqa: F821
sd.palettes = [(SDF("Region").inst, REGION_COLORS)]  # noqa: F821
sd.cols["Damage per resident per year"].fmt = 'c"$"#,##0'
sd.cols["Population"].fmt = "n#,##0"

# extra calcs on the shared datasources
ev.add(  # noqa: F821
    Col("Has Damage", "boolean", in_csv=False, formula="[Total Damage] > 0"),
    Col("Damage Log Bin", "real", "dimension", "quantitative", in_csv=False, caption="Damage of the event (log10 $, quarter-decade bins)",
        formula="IF [Total Damage] > 0 THEN FLOOR(LOG([Total Damage]) * 4) / 4 + 0.125 END"),
    Col("Is Hail", "boolean", in_csv=False, formula='[Magnitude Unit] = "inches (hail)"'),
    Col("Hail Size", "real", "dimension", "quantitative", in_csv=False, caption="Reported hail size (in)", formula="ROUND([Magnitude], 2)"),
    Col("Tornado Damage Event", "boolean", in_csv=False,
        formula='[Hazard Category] = "Tornado" AND [Total Damage] > 0 AND [Tornado Length (mi)] > 0'),
    Col("Region Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%", caption="Share of the region's events",
        formula="COUNT([Event ID]) / MIN({FIXED [Region]: COUNT([Event ID])})"),
    Col("Events per Month", "real", "measure", "quantitative", in_csv=False, fmt="n#,##0", caption="Events per month in this ENSO phase",
        formula="COUNT([Event ID]) / MIN({FIXED [ENSO Phase]: COUNTD(STR([Year]) + \"-\" + STR([Month]))})"),
    Col("Month Share", "real", "measure", "quantitative", in_csv=False, fmt="p0%", caption="Share of the hazard's events",
        formula="COUNT([Event ID]) / MIN({FIXED [Hazard Category]: COUNT([Event ID])})"),
)
fa.add(Col("Has Age", "boolean", in_csv=False, formula="NOT ISNULL([Age])"),  # noqa: F821
       Col("Age Bin", "real", "dimension", "quantitative", in_csv=False, caption="Age at death (5-year bins)",
           formula="FLOOR([Age] / 5) * 5 + 2.5"))
E_ = lambda c, d="none", t="nk": F(ev.name, c, d, t)  # noqa: E731,F821
for i, (fld, mp) in enumerate(ev.palettes):  # noqa: F821
    if fld == "[:Measure Names]":
        ev.palettes[i] = (fld, {E_("Events Share", "usr", "qk").full: EVENTS_C, E_("Deaths Share", "usr", "qk").full: DEATHS_C,  # noqa: F821
                                E_("Damage Share", "usr", "qk").full: DAMAGE_C})
ev.palettes.append((E_("ENSO Phase").inst, ENSO_COLORS))  # noqa: F821
A_ = lambda c, d="none", t="nk": F(fa.name, c, d, t)  # noqa: E731,F821
T_ = lambda c, d="none", t="nk": F(tr.name, c, d, t)  # noqa: E731,F821
C_ = lambda c, d="none", t="nk": F(cy.name, c, d, t)  # noqa: E731,F821

GFE, GFA, GFT, GFC = E_("Global Filter"), A_("Global Filter"), T_("Global Filter"), C_("Global Filter")
EVN, FAT = E_("Events", "usr", "qk"), A_("Fatalities", "usr", "qk")
TIP = tip  # noqa: F821
NLc = NL  # noqa: F821
AKHI = ["Alaska", "Hawaii"]

# ============================================================================ 1 DISTRIBUTIONS
STATS = [EL(c, "usr", "qk") for c in ["N", "Mean", "SD", "Min", "Q1", "Median", "Q3", "Max"]]
add(Sheet("E1 Summary Statistics", el, rows=f"({EL('Level').full} / {EL('Attribute').full})", cols=f"[{el.name}].[:Measure Names]",  # noqa: F821
          title="E1  Summary statistics of the main quantitative attributes",
          subtitle="Computed by Tableau on the integrated tables (event, fatality, county-year and FEMA-declaration level).",
          bool_filters=[EL("League Filter")], measure_values=STATS,
          sorts=[(EL("Level"), EL("Order", "min", "qk"), "ASC", "rows"), (EL("Attribute"), EL("Order", "min", "qk"), "ASC", "rows")],
          header_widths=[(EL("Level").full, 110), (EL("Attribute").full, 240)],
          panes=[Pane(mark="Text", text=[f"[{el.name}].[Multiple Values]"])]))

DLB = E_("Damage Log Bin", "none", "qk")
add(Sheet("E2 Damage Histogram", ev, rows=EVN.full, cols=DLB.full,  # noqa: F821
          title="E2  How costly is a damaging event? Histogram of damage (log scale)",
          subtitle="Events with any reported damage, in quarter-decade bins of log10 dollars (3 = $1k, 6 = $1M, 9 = $1B). 2025 dollars.",
          bool_filters=[GFE, E_("Has Damage")], axis_ranges=[(DLB.full, "cols", 0, 11)],
          axis_titles=[(DLB.full, "cols", "log10 damage ($)"), (EVN.full, "rows", "Events")],
          panes=[Pane(mark="Bar", mark_color=DAMAGE_C, mark_size=6.0,
                      tooltip_runs=TIP(("log10 damage around ", DLB), (NLc + "Events: ", EVN)))]))

AB = A_("Age Bin", "none", "qk")
add(Sheet("E3 Age at Death", fa, rows=FAT.full, cols=AB.full,  # noqa: F821
          title="E3  Who dies? Histogram of age at death",
          subtitle="Storm fatalities with a recorded age, 5-year bins.",
          bool_filters=[GFA, A_("Has Age")], axis_titles=[(AB.full, "cols", "Age at death (years)"), (FAT.full, "rows", "Deaths")],
          panes=[Pane(mark="Bar", mark_color=DEATHS_C, mark_size=7.0,
                      tooltip_runs=TIP(("Age around ", AB), (NLc + "Deaths: ", FAT)))]))

HS = E_("Hail Size", "none", "qk")
add(Sheet("E4 Reported Hail Sizes", ev, rows=EVN.full, cols=HS.full,  # noqa: F821
          title="E4  Reported hail sizes: a continuous attribute that is not continuous",
          subtitle="Hail reports by size (0.01 inch). Spikes at coin and ball sizes: penny 0.75, quarter 1.00, golf ball 1.75.",
          bool_filters=[GFE, E_("Is Hail")], axis_ranges=[(HS.full, "cols", 0, 4.5)],
          axis_titles=[(HS.full, "cols", "Hail size (inches)"), (EVN.full, "rows", "Reports")],
          panes=[Pane(mark="Bar", mark_color=HAZ_COLORS["Thunderstorm & Hail"], mark_size=2.0,  # noqa: F821
                      tooltip_runs=TIP(("Hail size ", HS), (" in", None), (NLc + "Reports: ", EVN)))]))

# ============================================================================ 2 RELATIONSHIPS
PRR = CPF("Pearson r", "usr", "qk")
add(Sheet("R1 Correlation Matrix", cp, rows=CPF("Attribute A").full, cols=CPF("Attribute B").full,  # noqa: F821
          title="R1  Which county attributes move together? Correlation matrix (3,144 counties)",
          subtitle="Pearson r of log10(x + 1) decade totals, computed by Tableau (CORR); blue = positive, red = negative.",
          bool_filters=[CPF("Region Filter")], hide_field_labels=True,
          sorts=[(CPF("Attribute A"), CPF("Order A", "min", "qk"), "ASC", "rows"), (CPF("Attribute B"), CPF("Order B", "min", "qk"), "ASC", "columns")],
          palette_rules=[(PRR, "Correlation", "interpolated", None, False, 0)],
          styles=(f'<style-rule element="header"><format attr="font-size" value="8" />'
                  f'<format attr="text-orientation" field="{CPF("Attribute B").full}" value="-90" />'
                  f'<format attr="height" field="{CPF("Attribute B").full}" value="96" /></style-rule>'),
          panes=[Pane(mark="Square", color=PRR, text=[PRR], labels=True,
                      tooltip_runs=TIP(("#", CPF("Attribute A")), (" vs ", CPF("Attribute B")), (NLc + "Pearson r: ", PRR)))]))

TLEN, TDMG = E_("Tornado Length (mi)", "sum", "qk"), E_("Total Damage", "sum", "qk")
add(Sheet("R2 Tornado Path vs Damage", ev, rows=TDMG.full, cols=TLEN.full,  # noqa: F821
          title="R2  Do longer tornado paths cost more?",
          subtitle="One dot per damaging tornado, both axes logarithmic; colour = EF rating.",
          bool_filters=[GFE, E_("Tornado Damage Event")], log_axes=[(TDMG.full, "rows"), (TLEN.full, "cols")],
          axis_titles=[(TLEN.full, "cols", "Path length (miles, log)"), (TDMG.full, "rows", "Damage ($, log)")],
          panes=[Pane(mark="Circle", color=E_("Tornado Rating"), lod=[E_("Event ID", "none", "ok")], opacity=0.55, mark_size=0.6,
                      tooltip_runs=TIP(("#", E_("Tornado Rating")), (NLc + "Path length: ", TLEN), (" mi", None), (NLc + "Damage: ", TDMG)))]))

POP, EVC = CDF("Population", "sum", "qk"), CDF("Events", "sum", "qk")
add(Sheet("R3 Population vs Reports", cd, rows=EVC.full, cols=POP.full,  # noqa: F821
          title="R3  Do more people mean more storm reports?",
          subtitle="One dot per county: 2016-2025 events against population, both axes logarithmic; colour = Census region.",
          bool_filters=[CDF("Region Filter"), CDF("Has Events")], log_axes=[(EVC.full, "rows"), (POP.full, "cols")],
          axis_titles=[(POP.full, "cols", "County population (log)"), (EVC.full, "rows", "Events (log)")],
          panes=[Pane(mark="Circle", color=CDF("Region"), lod=[CDF("County FIPS")], opacity=0.5, mark_size=0.6,
                      tooltip_runs=TIP(("#", CDF("County Label", "attr", "nk")), (NLc + "Population: ", POP), (NLc + "Events: ", EVC)))]))

DPRY, DECL = SDF("Damage per resident per year", "sum", "qk"), SDF("FEMA declarations", "sum", "qk")
add(Sheet("R4 State Damage vs Declarations", sd, rows=DECL.full, cols=DPRY.full,  # noqa: F821
          title="R4  Do the most damaged states get the most declarations?",
          subtitle="One dot per state; x = damage per resident per year (log), y = FEMA weather declarations 2016-2025.",
          bool_filters=[SDF("Region Filter")], log_axes=[(DPRY.full, "cols")],
          axis_titles=[(DPRY.full, "cols", "Damage per resident per year ($, log)"), (DECL.full, "rows", "FEMA declarations")],
          panes=[Pane(mark="Circle", color=SDF("Region"), lod=[SDF("State")], text=[SDF("State Abbr")], labels=True, opacity=0.8, mark_size=1.4,
                      tooltip_runs=TIP(("#", SDF("State")), (NLc + "Damage per resident per year: ", DPRY), (NLc + "Declarations: ", DECL)))]))

# ============================================================================ 3 CATEGORY COMPARISONS
SH3 = [E_("Events Share", "usr", "qk"), E_("Deaths Share", "usr", "qk"), E_("Damage Share", "usr", "qk")]
add(Sheet("C1 Shares by Hazard", ev, rows=f"({E_('Hazard Category').full} / [{ev.name}].[:Measure Names])",  # noqa: F821
          cols=f"[{ev.name}].[Multiple Values]",  # noqa: F821
          title="C1  Frequent, deadly or costly? Each hazard's share of events, deaths and damage",
          subtitle="Blue = share of events, red = share of deaths, amber = share of damage (all within the selected years and region).",
          bool_filters=[GFE], context=True, measure_values=SH3, header_widths=[(E_("Hazard Category").full, 150)],
          sorts=[(E_("Hazard Category"), E_("Deaths", "sum", "qk"), "DESC", "rows")],
          axis_titles=[(f"[{ev.name}].[Multiple Values]", "cols", "Share")],  # noqa: F821
          panes=[Pane(mark="Bar", color=f"[{ev.name}].[:Measure Names]", text=[f"[{ev.name}].[Multiple Values]"], labels=True,  # noqa: F821
                      tooltip_runs=TIP(("#", E_("Hazard Category")), (NLc + "Events: ", SH3[0]), (NLc + "Deaths: ", SH3[1]),
                                       (NLc + "Damage: ", SH3[2])))]))
sheets[-1].hide_headers = [(f"[{ev.name}].[:Measure Names]", "rows")]  # noqa: F821

add(Sheet("C2 Where People Die", fa, rows=A_("Location Group").full, cols=A_("Hazard Category").full,  # noqa: F821
          title="C2  Where are people when storms kill them?",
          subtitle="Highlight table of fatalities by place of death and hazard; darker = more deaths.",
          bool_filters=[GFA], sorts=[(A_("Location Group"), FAT, "DESC", "rows")], hide_field_labels=True,
          header_widths=[(A_("Location Group").full, 150)],
          styles=(f'<style-rule element="header"><format attr="font-size" value="8" />'
                  f'<format attr="text-orientation" field="{A_("Hazard Category").full}" value="-90" />'
                  f'<format attr="height" field="{A_("Hazard Category").full}" value="92" /></style-rule>'),
          palette_rules=[(FAT, "Storm heat", "interpolated", None, False)],
          panes=[Pane(mark="Square", color=FAT, text=[FAT], labels=True,
                      tooltip_runs=TIP(("#", A_("Hazard Category")), (", ", A_("Location Group")), (NLc + "Deaths: ", FAT)))]))

RSH = E_("Region Share", "usr", "qk")
add(Sheet("C3 Hazard Mix by Region", ev, rows=E_("Region").full, cols=RSH.full,  # noqa: F821
          title="C3  Does each region face the same hazards?",
          subtitle="100% bars: share of each Census region's events by hazard category.",
          bool_filters=[GFE], context=True, header_widths=[(E_("Region").full, 90)], axis_titles=[(RSH.full, "cols", "Share of the region's events")],
          panes=[Pane(mark="Bar", color=E_("Hazard Category"), text=[RSH], labels=True,
                      tooltip_runs=TIP(("#", E_("Region")), (NLc + "", E_("Hazard Category")), (": ", RSH), (NLc + "Events: ", EVN)))]))

EPM = E_("Events per Month", "usr", "qk")
add(Sheet("C4 ENSO Phase by Hazard", ev, rows=E_("Hazard Category").full, cols=EPM.full,  # noqa: F821
          title="C4  Does El Nino or La Nina change how often hazards strike?",
          subtitle="Events per month spent in each ENSO phase (log axis): red = El Nino, blue = La Nina, gold = neutral.",
          bool_filters=[GFE], context=True, log_axes=[(EPM.full, "cols")], header_widths=[(E_("Hazard Category").full, 150)],
          sorts=[(E_("Hazard Category"), EVN, "DESC", "rows")], axis_titles=[(EPM.full, "cols", "Events per month (log)")],
          panes=[Pane(mark="Circle", color=E_("ENSO Phase"), mark_size=1.6, opacity=0.9,
                      tooltip_runs=TIP(("#", E_("Hazard Category")), (", ", E_("ENSO Phase")), (NLc + "Events per month: ", EPM)))]))

# ============================================================================ 4 TIME
YR = E_("Year", "none", "ok")
add(Sheet("T1 Events per Year", ev, rows=EVN.full, cols=YR.full,  # noqa: F821
          title="T1  Are storm reports becoming more frequent?",
          subtitle="Events per year by hazard category (log axis so small hazards stay readable).",
          bool_filters=[GFE], log_axes=[(EVN.full, "rows")], axis_titles=[(EVN.full, "rows", "Events (log)"), (YR.full, "cols", "")],
          panes=[Pane(mark="Line", color=E_("Hazard Category"), mark_size=1.4,
                      tooltip_runs=TIP(("#", E_("Hazard Category")), (", ", YR), (NLc + "Events: ", EVN)))]))

MSH = E_("Month Share", "usr", "qk")
MO = E_("Month", "none", "ok")
add(Sheet("T2 Seasonal Profile", ev, rows=E_("Hazard Category").full, cols=MO.full,  # noqa: F821
          title="T2  When in the year does each hazard strike?",
          subtitle="Calendar heatmap: share of each hazard's events falling in each month (rows sum to 100%). Darker = more of the year's events.",
          bool_filters=[GFE], context=True, header_widths=[(E_("Hazard Category").full, 150)], hide_field_labels=True,
          palette_rules=[(MSH, "Storm heat", "interpolated", None, False)],
          panes=[Pane(mark="Square", color=MSH, text=[MSH], labels=True,
                      tooltip_runs=TIP(("#", E_("Hazard Category")), (", month ", MO), (NLc + "Share of the hazard's events: ", MSH)))]))

AYR = A_("Year", "none", "ok")
add(Sheet("T3 Deaths per Year", fa, rows=FAT.full, cols=AYR.full,  # noqa: F821
          title="T3  Is the death toll changing?",
          subtitle="Storm fatalities per year, stacked by hazard category.",
          bool_filters=[GFA], axis_titles=[(FAT.full, "rows", "Deaths"), (AYR.full, "cols", "")],
          panes=[Pane(mark="Bar", color=A_("Hazard Category"),
                      tooltip_runs=TIP(("#", A_("Hazard Category")), (", ", AYR), (NLc + "Deaths: ", FAT)))]))

# ============================================================================ 5 GEOGRAPHY
DPM = A_("Deaths per Million", "usr", "qk")
add(Sheet("G1 Deaths per Million", fa, rows=gen_lat(fa.name), cols=gen_lon(fa.name), map_view=True,  # noqa: F821
          title="G1  Where is severe weather deadliest per person?",
          subtitle="Filled map: storm deaths per million residents over the selected years (lower 48). Darker = more deadly.",
          bool_filters=[GFA], context=True, cat_filters=[(A_("State"), AKHI, True)],
          palette_rules=[(DPM, "Storm heat", "interpolated", None, False)],
          panes=[Pane(mark="Multipolygon", color=DPM, lod=[A_("State")], geometry=True,
                      tooltip_runs=TIP(("#", A_("State")), (NLc + "Deaths per million residents: ", DPM), (NLc + "Deaths: ", FAT)))]))

DPR = C_("Damage per Resident", "usr", "qk")
add(Sheet("G2 County Damage per Resident", cy, rows=gen_lat(cy.name), cols=gen_lon(cy.name), map_view=True,  # noqa: F821
          title="G2  Which counties lose the most per resident?",
          subtitle="Filled map: total damage per resident over the selected years, in five tiers (2025 dollars).",
          bool_filters=[GFC], context=True, cat_filters=[(C_("State"), AKHI, True)],
          panes=[Pane(mark="Multipolygon", color=C_("Damage Tier", "usr", "nk"), lod=[C_("State"), C_("County")], geometry=True,
                      tooltip_runs=TIP(("#", C_("County")), (", ", C_("State")), (NLc + "Damage per resident: ", DPR)))]))

TLA, TLO = T_("Latitude", "avg", "qk"), T_("Longitude", "avg", "qk")
add(Sheet("G3 Tornado Touch-downs", tr, rows=TLA.full, cols=TLO.full, map_view=True,  # noqa: F821
          title="G3  Where do tornadoes touch down?",
          subtitle="One dot per tornado at its touch-down point (lower 48); colour = EF rating, darker = stronger.",
          bool_filters=[GFT, T_("Is Start")], cat_filters=[(T_("State"), AKHI, True)],
          panes=[Pane(mark="Circle", color=T_("Tornado Rating"), lod=[T_("Event ID", "none", "ok")], opacity=0.75, mark_size=0.6,
                      tooltip_runs=TIP(("#", T_("Tornado Rating")), (NLc + "", T_("County")), (", ", T_("State")),
                                       (NLc + "Date: ", T_("Begin Date", "none", "ok"))))]))
tr.add(Col("Is Start", "boolean", in_csv=False, formula="[Point] = 0"))  # noqa: F821

# ============================================================================ dashboards
dashboards = []
OWN_EDA = {"1": "Ahmed Ashraf", "2": "Muhammad Abdullah", "3": "Zaid Abassi", "4": "Muhammad (T1, T2), Zaid (T3)", "5": "Ahmed (G1, G2), Zaid (G3)"}
STRIP = "#ffffff"


def page(name, title, sub, owner):
    d = Dash(name, W, H)  # noqa: F821
    header(d, title, sub, "EDA owner: " + owner)  # noqa: F821
    controls(d, ("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5"))  # noqa: F821
    dashboards.append(d)
    return d


def strip(d, s):
    d.text(s, 0, 830, W, 30, bg=STRIP, pad=2)  # noqa: F821


d1 = page("1 Distributions", "1  Distributions: what do the main quantitative attributes look like?",
          "Assignment 2 EDA on the integrated NOAA + Census + FEMA + ONI + CPI tables. The year, hazard, region and ENSO controls apply to every view.",
          OWN_EDA["1"])
d1.sheet("E1 Summary Statistics", 0, 124, W, 330)
d1.sheet("E2 Damage Histogram", 0, 454, 534, 376)
d1.sheet("E3 Age at Death", 534, 454, 533, 376)
d1.sheet("E4 Reported Hail Sizes", 1067, 454, 533, 376)
strip(d1, run("Reading: E1 gives the numbers, E2-E4 the shapes. Damage spans eight orders of magnitude; age at death peaks late; hail sizes are reported "
              "as familiar objects, not measured.", size=9, color=INK))  # noqa: F821

d2 = page("2 Relationships", "2  Relationships: which attributes go together?",
          "County and state decade totals (3,144 counties, 51 states) and 2016-2025 tornado events.", OWN_EDA["2"])
d2.sheet("R1 Correlation Matrix", 0, 124, 800, 706)
d2.sheet("R2 Tornado Path vs Damage", 800, 124, 400, 353)
d2.sheet("R3 Population vs Reports", 1200, 124, 400, 353)
d2.sheet("R4 State Damage vs Declarations", 800, 477, 800, 353)
strip(d2, legend_text(REGION_COLORS, "R3-R4 region: ") + legend_text(EF_COLORS, "   R2 EF rating: "))  # noqa: F821

d3 = page("3 Categories", "3  Category comparisons: how do hazards, places and climate phases differ?",
          "Hazard categories, places of death, Census regions and ENSO phases compared side by side.", OWN_EDA["3"])
d3.sheet("C1 Shares by Hazard", 0, 124, 800, 706)
d3.sheet("C2 Where People Die", 800, 124, 800, 353)
d3.sheet("C3 Hazard Mix by Region", 800, 477, 400, 353)
d3.sheet("C4 ENSO Phase by Hazard", 1200, 477, 400, 353)
strip(d3, legend_text({"Events": EVENTS_C, "Deaths": DEATHS_C, "Damage": DAMAGE_C}, "C1: ") +
      legend_text(HAZ_COLORS, "  C3: ").replace("    ", "  ") + legend_text(ENSO_COLORS, " C4: "))  # noqa: F821

d4 = page("4 Time", "4  Time series: how do storms change across years and seasons?",
          "Calendar year 2016-2025 and calendar month.", OWN_EDA["4"])
d4.sheet("T2 Seasonal Profile", 0, 124, 800, 706)
d4.sheet("T1 Events per Year", 800, 124, 800, 353)
d4.sheet("T3 Deaths per Year", 800, 477, 800, 353)
strip(d4, legend_text(HAZ_COLORS, "T1, T3 hazard colours: ") + run("   T2: darker = larger share of the hazard's events", size=9, color=INK))  # noqa: F821

d5 = page("5 Geography", "5  Geography: where are people, property and tornadoes hit?",
          "State and county boundaries from Tableau's built-in geocoding; tornado coordinates from NOAA. Lower 48 states shown.", OWN_EDA["5"])
d5.sheet("G3 Tornado Touch-downs", 0, 124, 960, 706)
d5.sheet("G1 Deaths per Million", 960, 124, 640, 353)
d5.sheet("G2 County Damage per Resident", 960, 477, 640, 353)
strip(d5, run("G1: darker = more deaths per million   ", size=9, color=INK) + legend_text(TIER_COLORS, "G2 damage per resident: ") +  # noqa: F821
      legend_text(EF_COLORS, "  G3: "))  # noqa: F821

for sh in sheets:  # noqa: F821
    for p_ in ("Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5"):
        if p_ not in sh.params_used:
            sh.params_used.append(p_)

DS_EDA = [ev, fa, cy, tr, el, cd, cp, sd]  # noqa: F821
xml = workbook_xml(DS_EDA, P, sheets, dashboards, [], active=ACTIVE, use_map=True)  # noqa: F821
out = OUTDIR / f"{OUTNAME}.twbx"  # noqa: F821
package(xml, out, {d.csv: CLEAN / d.csv for d in DS_EDA})  # noqa: F821
(ROOT / "build").mkdir(exist_ok=True)  # noqa: F821
(ROOT / "build" / f"{OUTNAME}.twb").write_text(xml, encoding="utf-8")  # noqa: F821
(ROOT / "build" / "layout.json").write_text(json.dumps({d.name: d.layout for d in dashboards}, indent=1))  # noqa: F821
print(out, f"{out.stat().st_size / 1e6:.1f} MB", len(sheets), "sheets", len(dashboards), "dashboards")  # noqa: F821
