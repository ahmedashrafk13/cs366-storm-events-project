"""
Statistics quoted in the report and deck for the advanced views V10 (parallel sets), V12 (parallel coordinates) and
V15 (treemap). Reads the cleaned tables only; writes data/clean/view_stats.json. Run after 01c_expert_tables.py.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
out = {}

# ---------------------------------------------------------------- V10 parallel sets (person-level fatality records)
fa = pd.read_csv(CLEAN / "storm_fatalities.csv")
N = len(fa)
heat = fa[fa["Hazard Category"] == "Heat & Drought"]
known_age = fa[fa["Age"].notna()]
out["sets"] = {
    "records": N,
    "direct_share": round((fa["Fatality Type"] == "Direct").mean(), 3),
    "heat_share": round(len(heat) / N, 3),
    "heat_indirect_share": round((heat["Fatality Type"] == "Indirect").mean(), 3),
    "indirect_from_heat_share": round((fa[fa["Fatality Type"] == "Indirect"]["Hazard Category"] == "Heat & Drought").mean(), 3),
    "heat_age_known_65plus": round((heat["Age"].dropna() >= 65).mean(), 3),
    "all_age_known_65plus": round((known_age["Age"] >= 65).mean(), 3),
    "age_unknown_share": round(fa["Age"].isna().mean(), 3),
    "place_other_unknown_share": round(fa["Location Group"].fillna("Other / unknown").eq("Other / unknown").mean(), 3),
    "vehicle_by_hazard": {h: round((g["Location Group"] == "In a vehicle").mean(), 3) for h, g in fa.groupby("Hazard Category")},
}

# ---------------------------------------------------------------- V12 parallel coordinates (state per-capita profiles)
sp = pd.read_csv(CLEAN / "state_profiles.csv")
base = sp[sp["Axis"] == 1]
pop = base.drop_duplicates(["State", "Year"]).groupby("State")["Population"].mean()
tot = base.groupby("State")[["Events", "Deaths", "Injuries", "Damage"]].sum()
yrs = base["Year"].nunique()
prof = pd.DataFrame({
    "Exposure": tot["Events"] / pop * 1e5 / yrs,
    "Economic loss": tot["Damage"] / pop / yrs,
    "Loss per event": tot["Damage"] / tot["Events"] / 1e3,
    "Lethality": tot["Deaths"] / tot["Events"] * 1e3,
    "Mortality": tot["Deaths"] / pop * 1e6 / yrs,
    "Morbidity": tot["Injuries"] / pop * 1e6 / yrs,
})
axes = list(prof.columns)
out["pcoords"] = {
    "states": len(prof),
    "adjacent_spearman": {f"{a} | {b}": round(spearmanr(prof[a], prof[b])[0], 2) for a, b in zip(axes, axes[1:])},
    "exposure_vs_lethality": round(spearmanr(prof["Exposure"], prof["Lethality"])[0], 2),
    "top_state": {a: prof[a].idxmax() for a in axes},
    "top_value": {a: round(float(prof[a].max()), 1) for a in axes},
    "ratio_max_min": {a: round(float(prof[a].max() / prof[a][prof[a] > 0].min()), 0) for a in axes},
}

# ---------------------------------------------------------------- V15 treemap (undeclared damage by county)
cy = pd.read_csv(CLEAN / "county_year_panel.csv")
cy["Undeclared"] = np.where(cy["Federal Declarations"].fillna(0) == 0, cy["Total Damage"].fillna(0), 0)
und = cy.groupby(["County Label"])["Undeclared"].sum().sort_values(ascending=False)
tot_dmg = cy["Total Damage"].fillna(0).sum()
by_state = cy.groupby("State Abbr")["Undeclared"].sum().sort_values(ascending=False)
out["treemap"] = {
    "undeclared_total_B": round(und.sum() / 1e9, 1),
    "undeclared_share": round(und.sum() / tot_dmg, 3),
    "top_counties": [[c, round(v / 1e9, 2)] for c, v in und.head(5).items()],
    "top10_share_of_undeclared": round(und.head(10).sum() / und.sum(), 3),
    "counties_with_undeclared": int((und > 0).sum()),
    "top_states": [[s, round(v / 1e9, 2)] for s, v in by_state.head(3).items()],
}

(CLEAN / "view_stats.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
