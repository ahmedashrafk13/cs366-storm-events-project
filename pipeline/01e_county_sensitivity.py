"""
Sensitivity of the county-level results to how multi-county NWS forecast zones are assigned to counties.

Primary rule (01_build_dataset.py): a zone record goes to the most populous county of the zone.
Alternative rule tested here: the record's damage, deaths and injuries are split across all counties of the zone in
proportion to their population (the NWS zone-county correlation file gives the membership).

Outputs data/clean/county_sensitivity.json with the measures the report quotes:
  - share of events / damage / deaths that sit in multi-county zone records (the part that can move at all)
  - Spearman rho between the two rules for county damage per resident
  - the response-gap counties (>= $100 damage per resident over the decade, no weather declaration) under both rules
  - the high-damage tercile class (> $20 per resident per year) under both rules
County-year declarations come from OpenFEMA and do not depend on the rule.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
RAW, CLEAN = ROOT / "data" / "raw", ROOT / "data" / "clean"

ev = pd.read_csv(CLEAN / "storm_events.csv", low_memory=False, dtype={"County FIPS": str},
                 usecols=["Event ID", "Year", "State Abbr", "County FIPS", "Zone Type", "Zone Name", "Zone Counties",
                          "Total Damage", "Deaths", "Injuries"])
cy = pd.read_csv(CLEAN / "county_year_panel.csv", dtype={"County FIPS": str})
pop = cy.groupby("County FIPS")["Population"].mean()
dec = cy.groupby("County FIPS")["Federal Declarations"].sum()
years = cy.groupby("County FIPS")["Year"].nunique()

bp = pd.read_csv(RAW / "nws_zone_county_bp16ap26.dbx", sep="|", header=None, dtype=str,
                 names=["STATE", "ZONE", "CWA", "NAME", "STATE_ZONE", "COUNTY", "FIPS", "TIME_ZONE", "FE_AREA", "LAT", "LON"])
bp["pop"] = bp["FIPS"].map(pop).fillna(0)
bp["key"] = bp["STATE"] + "|" + bp["NAME"].str.upper().str.strip()
members = bp.drop_duplicates(["key", "FIPS"])[["key", "FIPS", "pop"]]

multi = ev["Zone Type"].eq("Forecast Zone") & ev["Zone Counties"].gt(1) & ev["County FIPS"].notna()
ev["key"] = ev["State Abbr"] + "|" + ev["Zone Name"].fillna("").str.upper().str.strip()
m = ev[multi].merge(members, on="key", how="inner")
m = m[m.groupby("Event ID")["pop"].transform("sum") > 0]
m["w"] = m["pop"] / m.groupby("Event ID")["pop"].transform("sum")
split_ids = set(m["Event ID"])

MEAS = ["Total Damage", "Deaths", "Injuries"]
keep = ev[~ev["Event ID"].isin(split_ids)].groupby("County FIPS")[MEAS].sum()
spread = m.assign(**{c: m[c].fillna(0) * m["w"] for c in MEAS}).groupby("FIPS")[MEAS].sum()
spread.index.name = "County FIPS"
alt = keep.add(spread, fill_value=0)
prim = ev.groupby("County FIPS")[MEAS].sum()

counties = pop.index
P = prim.reindex(counties).fillna(0)
A = alt.reindex(counties).fillna(0)
dpr_p, dpr_a = P["Total Damage"] / pop, A["Total Damage"] / pop
annual_p, annual_a = dpr_p / years, dpr_a / years
gap_p = set(counties[(dpr_p >= 100) & (dec.reindex(counties).fillna(0) == 0)])
gap_a = set(counties[(dpr_a >= 100) & (dec.reindex(counties).fillna(0) == 0)])
hi_p, hi_a = set(counties[annual_p > 20]), set(counties[annual_a > 20])

tot = ev[MEAS].sum()
out = {
    "rule_primary": "multi-county zone record assigned to the zone's most populous county",
    "rule_alternative": "record split across all counties of the zone in proportion to population",
    "multi_county_zone_records": int(multi.sum()),
    "records_split": len(split_ids),
    "share_events_affected": round(len(split_ids) / len(ev), 3),
    "share_damage_affected": round(float(ev.loc[ev["Event ID"].isin(split_ids), "Total Damage"].sum() / tot["Total Damage"]), 3),
    "share_deaths_affected": round(float(ev.loc[ev["Event ID"].isin(split_ids), "Deaths"].sum() / tot["Deaths"]), 3),
    "counties": int(len(counties)),
    "spearman_damage_per_resident": round(float(spearmanr(dpr_p, dpr_a)[0]), 3),
    "spearman_deaths_per_resident": round(float(spearmanr(P["Deaths"] / pop, A["Deaths"] / pop)[0]), 3),
    "gap_counties_primary": len(gap_p),
    "gap_counties_alternative": len(gap_a),
    "gap_counties_in_both": len(gap_p & gap_a),
    "high_damage_class_primary": len(hi_p),
    "high_damage_class_alternative": len(hi_a),
    "high_damage_class_in_both": len(hi_p & hi_a),
    "top10_damage_per_resident_overlap": len(set(dpr_p.nlargest(10).index) & set(dpr_a.nlargest(10).index)),
}
(CLEAN / "county_sensitivity.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
