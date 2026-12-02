"""
Extra tables for the advanced views:
  data/clean/fema_declarations.csv  - one row per weather declaration (disaster number) 2016-2025: incident type, type,
                                      days from incident start to declaration (the federal response lag)
  data/clean/bivariate_cuts.json    - tercile cut-points for the bivariate county map (annual damage per resident,
                                      share of years with a declaration)
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, CLEAN = ROOT / "data" / "raw", ROOT / "data" / "clean"
REGION = {}
for r, states in {"Northeast": "CT ME MA NH RI VT NJ NY PA", "Midwest": "IL IN MI OH WI IA KS MN MO NE ND SD",
                  "South": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX",
                  "West": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items():
    for s in states.split():
        REGION[s] = r

f = pd.read_csv(RAW / "fema_declarations.csv", dtype={"fipsStateCode": str, "fipsCountyCode": str})
WEATHER = {"Severe Storm": "Severe storm", "Severe Storm(s)": "Severe storm", "Flood": "Flood", "Hurricane": "Hurricane / tropical",
           "Typhoon": "Hurricane / tropical", "Tropical Storm": "Hurricane / tropical", "Coastal Storm": "Hurricane / tropical",
           "Tornado": "Tornado", "Severe Ice Storm": "Winter storm / ice", "Snowstorm": "Winter storm / ice",
           "Winter Storm": "Winter storm / ice", "Freezing": "Winter storm / ice", "Mud/Landslide": "Flood", "Fire": "Fire"}
for c in ["incidentBeginDate", "incidentEndDate", "declarationDate"]:
    f[c] = pd.to_datetime(f[c], utc=True, errors="coerce")
f["Year"] = f["incidentBeginDate"].dt.year
f = f[f["declarationType"].isin(["DR", "EM"]) & f["incidentType"].isin(WEATHER) & f["Year"].between(2016, 2025)]
f = f[f["state"].isin(REGION)]
g = f.groupby("disasterNumber").agg(
    State=("state", "first"), IncidentType=("incidentType", "first"), DeclType=("declarationType", "first"),
    Title=("declarationTitle", "first"), Begin=("incidentBeginDate", "min"), End=("incidentEndDate", "max"),
    Declared=("declarationDate", "min"), Counties=("fipsCountyCode", lambda s: int((s != "000").sum())),
    IA=("iaProgramDeclared", "max"), IH=("ihProgramDeclared", "max"), PA=("paProgramDeclared", "max"), HM=("hmProgramDeclared", "max"),
).reset_index()
g["Year"] = g["Begin"].dt.year
g["Days to Declaration"] = (g["Declared"] - g["Begin"]).dt.days
g["Incident Days"] = (g["End"] - g["Begin"]).dt.days
g["Incident Group"] = g["IncidentType"].map(WEATHER)
g["Declaration Type"] = g["DeclType"].map({"DR": "Major disaster", "EM": "Emergency"})
g["Region"] = g["State"].map(REGION)
g["Individual Assistance"] = ((g["IA"] + g["IH"]) > 0).astype(int)
g["Declared Before Start"] = (g["Days to Declaration"] < 0).astype(int)
out = g.rename(columns={"disasterNumber": "Disaster Number", "State": "State Abbr", "Title": "Declaration Title"})[
    ["Disaster Number", "Year", "State Abbr", "Region", "Incident Group", "IncidentType", "Declaration Type", "Declaration Title",
     "Days to Declaration", "Incident Days", "Counties", "Individual Assistance", "Declared Before Start"]]
out = out.rename(columns={"IncidentType": "Incident Type"})
out["Begin Date"] = g["Begin"].dt.strftime("%Y-%m-%d")
out.to_csv(CLEAN / "fema_declarations.csv", index=False)

# bivariate cut-points (county decade, annualised)
cy = pd.read_csv(CLEAN / "county_year_panel.csv", dtype={"County FIPS": str})
cc = cy.groupby("County FIPS").agg(d=("Total Damage", "sum"), p=("Population", "mean"), yrs=("Year", "nunique"),
                                   dy=("Federal Declarations", lambda s: int((s > 0).sum())))
cc["adpr"] = cc["d"] / cc["p"] / cc["yrs"]
cc["dshare"] = cc["dy"] / cc["yrs"]
cuts = {"damage": [round(float(x), 2) for x in np.quantile(cc["adpr"], [1 / 3, 2 / 3])],
        "decl": [round(float(x), 2) for x in np.quantile(cc["dshare"], [1 / 3, 2 / 3])]}
(CLEAN / "bivariate_cuts.json").write_text(json.dumps(cuts))
print("declarations:", len(out), out["Declaration Type"].value_counts().to_dict())
print("median days by type:", out.groupby("Declaration Type")["Days to Declaration"].median().to_dict())
print("median days by group:", out[out["Declaration Type"] == "Major disaster"].groupby("Incident Group")["Days to Declaration"].median().to_dict())
print("cuts:", cuts)
