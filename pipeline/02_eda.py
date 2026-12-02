"""
Exploratory data analysis for Task 2 + numbers quoted in the slides/report.

Outputs
  figures/eda/*.png          - static EDA figures (used in the Task 2 deck and the report)
  data/clean/eda_stats.json  - every number quoted in the deliverables (single source of truth)
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
FIG = ROOT / "figures" / "eda"
FIG.mkdir(parents=True, exist_ok=True)

HAZ = {"Tornado": "#CC79A7", "Thunderstorm & Hail": "#0072B2", "Flooding": "#009E73", "Winter & Cold": "#9DD3F2",
       "Heat & Drought": "#D55E00", "Tropical Cyclone": "#E69F00", "Non-Convective Wind": "#555555",
       "Wildfire & Smoke": "#7A4A1E", "Coastal, Surf & Fog": "#F0E442"}
INK, MUTED, GRID = "#1f2a37", "#5f6b7a", "#e3e6ea"
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.titleweight": "bold", "axes.titlesize": 12,
                     "axes.titlecolor": INK, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "figure.dpi": 150,
                     "savefig.bbox": "tight", "savefig.facecolor": "white"})

ev = pd.read_csv(CLEAN / "storm_events.csv", dtype={"County FIPS": str}, low_memory=False)
fa = pd.read_csv(CLEAN / "storm_fatalities.csv", low_memory=False)
cy = pd.read_csv(CLEAN / "county_year_panel.csv", dtype={"County FIPS": str}, low_memory=False)
log = json.loads((CLEAN / "cleaning_log.json").read_text())
S: dict = {}


def save(fig, name):
    fig.savefig(FIG / f"{name}.png")
    plt.close(fig)


# ---------------------------------------------------------------- headline numbers
S["events"] = int(len(ev))
S["columns_events"] = int(ev.shape[1])
S["raw_rows"] = int(log["raw"]["details_rows"])
S["raw_cols"] = int(log["raw"]["details_cols"])
S["fatality_records"] = int(len(fa))
S["county_year_rows"] = int(len(cy))
S["tornado_count"] = int((ev["Event Type"] == "Tornado").sum())
S["tornado_paths"] = int(pd.read_csv(CLEAN / "tornado_tracks.csv", usecols=["Event ID"])["Event ID"].nunique())
S["deaths"] = int(ev["Deaths"].sum())
S["deaths_direct"] = int(ev["Deaths Direct"].sum())
S["injuries"] = int(ev["Injuries"].sum())
S["damage_total_B"] = round(ev["Total Damage"].sum() / 1e9, 1)
S["damage_property_B"] = round(ev["Property Damage"].sum() / 1e9, 1)
S["damage_crop_B"] = round(ev["Crop Damage"].sum() / 1e9, 1)
S["event_types"] = int(ev["Event Type"].nunique())
S["states"] = int(ev["State"].nunique())
S["counties_with_events"] = int(ev["County FIPS"].nunique())
S["billion_events"] = int(ev["Billion-Dollar Event"].sum())
dmg = ev["Total Damage"].fillna(0)
S["share_damage_billion_events"] = round(float(dmg[ev["Billion-Dollar Event"] == 1].sum() / dmg.sum()), 3)
top1 = dmg.sort_values(ascending=False).head(int(len(dmg) * 0.01)).sum()
S["share_damage_top1pct_events"] = round(float(top1 / dmg.sum()), 3)
S["share_events_zero_damage"] = round(float((dmg == 0).mean()), 3)
S["share_damage_not_estimated"] = round(float(1 - ev["Damage Estimated"].mean()), 3)

# per year
yr = ev.groupby("Year").agg(events=("Event ID", "count"), deaths=("Deaths", "sum"), damage=("Total Damage", "sum"))
S["events_per_year"] = yr["events"].to_dict()
S["deaths_per_year"] = yr["deaths"].to_dict()
S["damage_per_year_B"] = (yr["damage"] / 1e9).round(1).to_dict()

# by category
cat = ev.groupby("Hazard Category").agg(events=("Event ID", "count"), deaths=("Deaths", "sum"),
                                        injuries=("Injuries", "sum"), damage=("Total Damage", "sum"))
for c in ["events", "deaths", "damage"]:
    cat[c + "_share"] = cat[c] / cat[c].sum()
S["category"] = cat.round(4).reset_index().to_dict("records")
et = ev.groupby("Event Type").agg(events=("Event ID", "count"), deaths=("Deaths", "sum"), damage=("Total Damage", "sum"))
S["top_types_deaths"] = et["deaths"].sort_values(ascending=False).head(8).to_dict()
S["top_types_damage_B"] = (et["damage"].sort_values(ascending=False).head(8) / 1e9).round(1).to_dict()
heat = ev[ev["Event Type"].isin(["Heat", "Excessive Heat", "Extreme Heat"])]
S["heat_deaths"] = int(heat["Deaths"].sum())
S["heat_death_share"] = round(float(heat["Deaths"].sum() / ev["Deaths"].sum()), 3)
S["heat_damage_share"] = round(float(heat["Total Damage"].sum() / ev["Total Damage"].sum()), 4)

# per-capita states
stp = ev.groupby("State").agg(deaths=("Deaths", "sum"), damage=("Total Damage", "sum"), events=("Event ID", "count"),
                              pop=("State Population (avg)", "first"))
stp["damage_pc"] = stp["damage"] / stp["pop"]
stp["deaths_pm"] = stp["deaths"] / stp["pop"] * 1e6
stp["events_100k"] = stp["events"] / stp["pop"] * 1e5
S["top_states_damage_pc"] = stp["damage_pc"].sort_values(ascending=False).head(6).round(0).to_dict()
S["top_states_deaths_pm"] = stp["deaths_pm"].sort_values(ascending=False).head(6).round(1).to_dict()
S["top_states_damage_total_B"] = (stp["damage"].sort_values(ascending=False).head(6) / 1e9).round(1).to_dict()

# seasonality + diurnal
S["tornado_peak_month"] = int(ev[ev["Hazard Category"] == "Tornado"].groupby("Month").size().idxmax())
tor = ev[ev["Event Type"] == "Tornado"]
night = tor["Hour (local)"].isin([20, 21, 22, 23, 0, 1, 2, 3, 4, 5])
S["tornado_night_share"] = round(float(night.mean()), 3)
S["tornado_night_death_share"] = round(float(tor.loc[night, "Deaths"].sum() / max(tor["Deaths"].sum(), 1)), 3)
S["tornado_deaths"] = int(tor["Deaths"].sum())
efm = tor.groupby("Tornado Rating")["Tornado Length (mi)"].median()
S["tornado_median_length_by_ef"] = efm.round(2).to_dict()
efd = tor.groupby("Tornado Rating").agg(n=("Event ID", "count"), deaths=("Deaths", "sum"))
efd["death_share"] = efd["deaths"] / efd["deaths"].sum()
S["tornado_ef_counts"] = efd["n"].to_dict()
S["tornado_ef_death_share"] = efd["death_share"].round(3).to_dict()
strong = tor["Tornado Rating"].isin(["EF3", "EF4", "EF5"])
S["strong_tornado_share_count"] = round(float(strong.mean()), 3)
S["strong_tornado_share_deaths"] = round(float(tor.loc[strong, "Deaths"].sum() / max(tor["Deaths"].sum(), 1)), 3)

# ENSO
enso = ev.groupby(["ENSO Phase", "Year", "Month"]).size().groupby("ENSO Phase").mean()
S["enso_mean_events_per_month"] = enso.round(0).to_dict()
months_by_phase = ev.drop_duplicates(["Year", "Month"]).groupby("ENSO Phase").size().to_dict()
S["enso_months"] = months_by_phase

# narrative mining
S["power_outage_mentions"] = int(ev["Mentions Power Outage"].sum())
S["water_rescue_mentions"] = int(ev["Mentions Water Rescue"].sum())
fl = ev[ev["Hazard Category"] == "Flooding"]
S["flood_events_with_rescue_share"] = round(float(fl["Mentions Water Rescue"].mean()), 3)

# fatalities
fd = fa.copy()
S["fatality_median_age"] = float(fd["Age"].median())
S["fatality_male_share"] = round(float((fd["Sex"] == "Male").sum() / fd["Sex"].isin(["Male", "Female"]).sum()), 3)
S["fatality_age_missing_share"] = round(float(fd["Age"].isna().mean()), 3)
S["fatality_over65_share"] = round(float((fd["Age"] >= 65).sum() / fd["Age"].notna().sum()), 3)
S["fatality_location_share"] = (fd["Location Group"].value_counts(normalize=True).round(3)).to_dict()
flood_f = fd[fd["Hazard Category"] == "Flooding"]
S["flood_deaths_in_vehicle_share"] = round(float((flood_f["Location Group"] == "In a vehicle").mean()), 3)
tor_f = fd[fd["Event Type"] == "Tornado"]
S["tornado_deaths_mobile_home_share"] = round(float((tor_f["Location Group"] == "Mobile / trailer home").mean()), 3)
heat_f = fd[fd["Hazard Category"] == "Heat & Drought"]
S["heat_deaths_over65_share"] = round(float((heat_f["Age"] >= 65).sum() / max(heat_f["Age"].notna().sum(), 1)), 3)
S["heat_deaths_permanent_home_share"] = round(float((heat_f["Location Group"] == "At home (permanent)").mean()), 3)
S["rip_current_deaths"] = int(fd[fd["Event Type"] == "Rip Current"].shape[0])
S["rip_current_male_share"] = round(float((fd.loc[fd["Event Type"] == "Rip Current", "Sex"] == "Male").mean()), 3)
fy = fd.groupby(["Year", "Hazard Category"]).size().unstack(fill_value=0)
S["fatalities_by_year_category"] = fy.to_dict()

# FEMA gap (whole decade)
cc = cy.groupby(["County FIPS", "County Label", "State"]).agg(damage=("Total Damage", "sum"), pop=("Population", "mean"),
                                                             decl=("Federal Declarations", "sum")).reset_index()
cc["dpr"] = cc["damage"] / cc["pop"]
S["counties"] = int(len(cc))
S["counties_with_declaration"] = int((cc["decl"] > 0).sum())
S["covered_damage_share"] = round(float(cy.loc[cy["Federal Declarations"] > 0, "Total Damage"].sum() / cy["Total Damage"].sum()), 3)
gap = cc[(cc["decl"] == 0) & (cc["dpr"] >= 100)]
S["gap_counties"] = int(len(gap))
S["gap_counties_examples"] = gap.sort_values("dpr", ascending=False).head(8)[["County Label", "dpr"]].round(0).to_dict("records")
hi = cc[cc["dpr"] >= 100]
S["high_damage_counties"] = int(len(hi))
S["high_damage_counties_declared_share"] = round(float((hi["decl"] > 0).mean()), 3)
rho = cc[["dpr", "decl"]].corr(method="spearman").iloc[0, 1]
S["spearman_damage_pc_vs_declarations"] = round(float(rho), 3)
cyr = cy.groupby("Year").apply(lambda g: g.loc[g["Federal Declarations"] > 0, "Total Damage"].sum() / g["Total Damage"].sum())
S["covered_share_by_year"] = cyr.round(3).to_dict()
reg = cy.groupby("Region").apply(lambda g: g.loc[g["Federal Declarations"] > 0, "Total Damage"].sum() / g["Total Damage"].sum())
S["covered_share_by_region"] = reg.round(3).to_dict()

# data quality
S["missing_raw_pct"] = {k: v for k, v in log["raw_missing_pct"].items() if v > 0}
S["cleaning_steps"] = log["steps"]
S["coord_source"] = ev["Coord Source"].fillna("None").value_counts().to_dict()
S["zone_type"] = ev["Zone Type"].value_counts().to_dict()

# ======================================================================== FIGURES
# 1. raw missingness
miss = pd.Series(log["raw_missing_pct"]).sort_values(ascending=True)
miss = miss[miss > 0].tail(22)
fig, ax = plt.subplots(figsize=(7.5, 5.2))
ax.barh(miss.index, miss.values, color=np.where(miss.values > 50, "#d1495b", "#4e79a7"))
for i, v in enumerate(miss.values):
    ax.text(v + 1, i, f"{v:.0f}%", va="center", fontsize=8, color=MUTED)
ax.set_xlabel("% of raw records missing")
ax.set_title("Raw data quality: missing values per column (2016-2025 details file)", loc="left")
ax.set_xlim(0, 110)
ax.grid(axis="y", visible=False)
save(fig, "01_missing_values")

# 2. events per year by category (stacked)
py = ev.groupby(["Year", "Hazard Category"]).size().unstack(fill_value=0)[list(HAZ)]
fig, ax = plt.subplots(figsize=(7.5, 4))
bottom = np.zeros(len(py))
for c in HAZ:
    ax.bar(py.index, py[c], bottom=bottom, color=HAZ[c], label=c, width=0.75)
    bottom += py[c].values
ax.set_title("Recorded events per year by hazard category", loc="left")
ax.set_ylabel("Events")
ax.set_xticks(py.index)
ax.legend(ncol=3, fontsize=7.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1))
ax.grid(axis="x", visible=False)
save(fig, "02_events_per_year")

# 3. damage distribution (heavy tail)
d = ev.loc[ev["Total Damage"] > 0, "Total Damage"]
fig, ax = plt.subplots(figsize=(7.5, 4))
ax.hist(np.log10(d), bins=60, color="#f28e2b", edgecolor="white", linewidth=0.3)
ax.set_xlabel("Damage per event, 2025 US$ (log scale)")
ax.set_xticks(range(0, 11))
ax.set_xticklabels(["$1", "$10", "$100", "$1k", "$10k", "$100k", "$1M", "$10M", "$100M", "$1B", "$10B"])
ax.set_ylabel("Events")
ax.set_title("Damage is extremely skewed: most events cost little, a few cost billions", loc="left")
ax.text(0.98, 0.92, f"{S['share_events_zero_damage'] * 100:.0f}% of events report $0 damage\n"
        f"top 1% of events = {S['share_damage_top1pct_events'] * 100:.0f}% of all damage\n"
        f"{S['billion_events']} single events >= $1B", transform=ax.transAxes, ha="right", va="top", fontsize=9, color=INK)
ax.grid(axis="x", visible=False)
save(fig, "03_damage_distribution")

# 4. share of events / deaths / damage by category
sh = cat[["events_share", "deaths_share", "damage_share"]].loc[list(HAZ)]
fig, ax = plt.subplots(figsize=(7.5, 3.4))
left = np.zeros(3)
for c in HAZ:
    vals = sh.loc[c].values
    ax.barh(["Events", "Deaths", "Damage"], vals, left=left, color=HAZ[c], label=c, height=0.6)
    for k, v in enumerate(vals):
        if v > 0.07:
            ax.text(left[k] + v / 2, k, f"{v * 100:.0f}%", ha="center", va="center", fontsize=8, color="white")
    left += vals
ax.invert_yaxis()
ax.set_xlim(0, 1)
ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
ax.set_title("What happens most is not what kills or costs most", loc="left")
ax.legend(ncol=3, fontsize=7.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.15))
ax.grid(visible=False)
save(fig, "04_category_shares")

# 5. seasonality heatmap
sm = ev.groupby(["Hazard Category", "Month"]).size().unstack(fill_value=0)
sm = sm.div(sm.sum(axis=1), axis=0).loc[list(HAZ)]
fig, ax = plt.subplots(figsize=(7.5, 3.8))
im = ax.imshow(sm.values, cmap="Oranges", aspect="auto")
ax.set_xticks(range(12))
ax.set_xticklabels(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
ax.set_yticks(range(len(sm)))
ax.set_yticklabels(sm.index)
ax.grid(False)
ax.set_title("Seasonal fingerprint: share of each hazard's events by month", loc="left")
fig.colorbar(im, ax=ax, fraction=0.025, format=matplotlib.ticker.PercentFormatter(1.0))
save(fig, "05_seasonality")

# 6. diurnal
hr = ev.groupby(["Hazard Category", "Hour (local)"]).size().unstack(fill_value=0)
hr = hr.div(hr.sum(axis=1), axis=0)
fig, ax = plt.subplots(figsize=(7.5, 3.6))
for c in ["Tornado", "Thunderstorm & Hail", "Flooding", "Winter & Cold", "Heat & Drought"]:
    ax.plot(hr.columns, hr.loc[c], color=HAZ[c], lw=2, label=c)
ax.axvspan(20, 23.5, color="#1f2a37", alpha=0.06)
ax.axvspan(-0.5, 5.5, color="#1f2a37", alpha=0.06)
ax.set_xlim(-0.5, 23.5)
ax.set_xticks(range(0, 24, 3))
ax.set_xlabel("Local hour of onset")
ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
ax.set_title("Time of day: convective hazards peak late afternoon (night shaded)", loc="left")
ax.legend(fontsize=8, frameon=False)
save(fig, "06_hour_of_day")

# 7. county relationship: damage per resident vs declarations
fig, ax = plt.subplots(figsize=(7.5, 4))
x = cc["dpr"].clip(lower=0.01)
colors = np.where(cc["decl"] > 0, "#2a6f97", np.where(cc["dpr"] >= 100, "#d1495b", "#b8c2cc"))
jit = cc["decl"] + np.random.default_rng(0).uniform(-0.25, 0.25, len(cc))
ax.scatter(x, jit, s=6, c=colors, alpha=0.6, linewidths=0)
ax.set_xscale("log")
ax.axvline(100, color="#d1495b", lw=1, ls="--")
ax.set_xlabel("Storm damage per resident, 2016-2025 (2025 US$, log scale)")
ax.set_ylabel("Federal weather declarations")
ax.set_title(f"Damage vs. federal declarations by county (Spearman rho = {S['spearman_damage_pc_vs_declarations']:.2f})", loc="left")
ax.text(0.02, 0.95, f"Red: {S['gap_counties']} counties with >= $100 per resident\nand no weather declaration all decade",
        transform=ax.transAxes, va="top", fontsize=9, color="#d1495b")
save(fig, "07_damage_vs_declarations")

# 8. fatality age distribution by sex
fig, ax = plt.subplots(figsize=(7.5, 3.6))
bins = np.arange(0, 105, 5)
for sx, col in [("Male", "#4e79a7"), ("Female", "#f28e2b")]:
    ax.hist(fd.loc[fd["Sex"] == sx, "Age"].dropna(), bins=bins, alpha=0.75, color=col, label=sx, edgecolor="white")
ax.axvline(S["fatality_median_age"], color=INK, lw=1, ls="--")
ax.text(S["fatality_median_age"] + 1, ax.get_ylim()[1] * 0.92, f"median {S['fatality_median_age']:.0f}", fontsize=8.5)
ax.set_xlabel("Age at death")
ax.set_ylabel("Fatalities")
ax.set_title(f"Who dies: {S['fatality_male_share'] * 100:.0f}% male; ages skew older", loc="left")
ax.legend(frameon=False)
ax.grid(axis="x", visible=False)
save(fig, "08_fatality_age_sex")

# 9. outlier view: box plot of damage by category (log)
fig, ax = plt.subplots(figsize=(7.5, 3.8))
data = [np.log10(ev.loc[(ev["Hazard Category"] == c) & (ev["Total Damage"] > 0), "Total Damage"]) for c in HAZ]
bp = ax.boxplot(data, orientation="horizontal", tick_labels=list(HAZ), patch_artist=True, showfliers=True,
                flierprops=dict(marker="o", markersize=2, alpha=0.3, markeredgecolor=MUTED))
for patch, c in zip(bp["boxes"], HAZ):
    patch.set_facecolor(HAZ[c])
    patch.set_alpha(0.8)
ax.set_xticks(range(0, 11, 2))
ax.set_xticklabels(["$1", "$100", "$10k", "$1M", "$100M", "$10B"])
ax.set_title("Outliers: damage per event (events with damage > $0, log scale)", loc="left")
ax.invert_yaxis()
save(fig, "09_damage_outliers")

# 10. pipeline diagram
fig, ax = plt.subplots(figsize=(11, 4.6))
ax.axis("off")
ax.set_xlim(0, 11)
ax.set_ylim(0, 4.6)
src = ["NOAA Storm Events: details\n(main, 51 cols)", "NOAA: fatalities", "NOAA: locations", "Census county\npopulation (V2019, V2025)",
       "OpenFEMA disaster\ndeclarations v2", "NOAA CPC Oceanic\nNino Index", "NWS zone-county file\n+ BLS CPI-U (FRED)"]
for i, t in enumerate(src):
    y = 4.1 - i * 0.6
    ax.add_patch(plt.Rectangle((0.1, y - 0.24), 2.4, 0.48, fc="#eef2f6", ec="#c9d2dc"))
    ax.text(1.3, y, t, ha="center", va="center", fontsize=7.5, color=INK)
    ax.annotate("", xy=(3.4, 2.3), xytext=(2.5, y), arrowprops=dict(arrowstyle="-", color="#c9d2dc", lw=0.8))
ax.add_patch(plt.Rectangle((3.4, 0.6), 3.4, 3.4, fc="#1f2a37", ec="#1f2a37"))
steps = ("Python pipeline (01_build_dataset.py)\n\n1 dedupe, keep 50 states + DC\n2 zone -> county (code, then name)\n"
         "3 timestamps -> UTC, duration\n4 parse damage text (K/M/B), CPI to 2025 USD\n5 validate + back-fill coordinates\n"
         "6 hazard taxonomy (9 groups)\n7 narrative keyword flags\n8 join ONI, population, FEMA")
ax.text(5.1, 2.3, steps, ha="center", va="center", fontsize=7.8, color="white", linespacing=1.35)
outs = [f"storm_events.csv\n{S['events']:,} rows x {S['columns_events']} cols", f"storm_fatalities.csv\n{S['fatality_records']:,} people",
        f"county_year_panel.csv\n{S['county_year_rows']:,} county-years", f"tornado_tracks.csv\n{S['tornado_paths']:,} tornado paths"]
for i, t in enumerate(outs):
    y = 3.7 - i * 0.95
    ax.add_patch(plt.Rectangle((7.6, y - 0.33), 2.3, 0.66, fc="#fff4e6", ec="#f28e2b"))
    ax.text(8.75, y, t, ha="center", va="center", fontsize=8, color=INK)
    ax.annotate("", xy=(7.6, y), xytext=(6.8, 2.3), arrowprops=dict(arrowstyle="->", color="#f28e2b", lw=1))
ax.text(10.05, 2.3, "Tableau\n4 dashboards\n16 visualizations", ha="left", va="center", fontsize=8.5, color=INK, weight="bold")
save(fig, "10_pipeline")

(CLEAN / "eda_stats.json").write_text(json.dumps(S, indent=2, default=str))
print(json.dumps({k: S[k] for k in ["events", "deaths", "injuries", "damage_total_B", "billion_events",
                                    "share_damage_top1pct_events", "heat_death_share", "flood_deaths_in_vehicle_share",
                                    "tornado_deaths_mobile_home_share", "tornado_night_share", "tornado_night_death_share",
                                    "covered_damage_share", "gap_counties", "spearman_damage_pc_vs_declarations"]}, indent=1))
