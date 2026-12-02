"""
CS 366 Semester Project - Storm Events data pipeline
=====================================================
Builds the analysis-ready tables used by the Tableau dashboards from SEVEN raw sources:

  1. NOAA NCEI Storm Events - DETAILS     (one row per storm event, 51 columns)   <- MAIN dataset
  2. NOAA NCEI Storm Events - FATALITIES  (one row per person killed)
  3. NOAA NCEI Storm Events - LOCATIONS   (one row per reported lat/lon point of an event)
  4. U.S. Census Bureau county population estimates (Vintage 2019 + Vintage 2025)
  5. OpenFEMA Disaster Declarations Summaries (v2)
  6. NOAA CPC Oceanic Nino Index (ONI)  -> El Nino / La Nina phase
  7. NWS zone-to-county correlation file (bp16ap26.dbx) + BLS CPI-U (via FRED) for inflation

Every cleaning decision is logged to data/clean/cleaning_log.json so it can be reported
in the slides/report (Task 2 asks for transparent, documented pre-processing).

Run:  python pipeline/01_build_dataset.py
"""
from __future__ import annotations

import glob
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "clean"
OUT.mkdir(parents=True, exist_ok=True)

YEARS = list(range(2016, 2026))          # one full decade, 2016-2025
import os
if os.environ.get("YEARS"):              # dev override, e.g. YEARS=2017
    YEARS = [int(y) for y in os.environ["YEARS"].split(",")]
LOG: dict = {"steps": []}


def log(step: str, **kv):
    entry = {"step": step, **kv}
    LOG["steps"].append(entry)
    print(f"[{len(LOG['steps']):02d}] {step}: " + ", ".join(f"{k}={v}" for k, v in kv.items()))


def latest(kind: str, year: int) -> Path:
    files = sorted(RAW.glob(f"StormEvents_{kind}-ftp_v1.0_d{year}_c*.csv.gz"))
    if not files:
        raise FileNotFoundError(f"{kind} {year}")
    return files[-1]          # newest NCEI revision ("c" = creation date)


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------
STATE_ABBR = {
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA",
    "COLORADO": "CO", "CONNECTICUT": "CT", "DELAWARE": "DE", "DISTRICT OF COLUMBIA": "DC",
    "FLORIDA": "FL", "GEORGIA": "GA", "HAWAII": "HI", "IDAHO": "ID", "ILLINOIS": "IL",
    "INDIANA": "IN", "IOWA": "IA", "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA",
    "MAINE": "ME", "MARYLAND": "MD", "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN",
    "MISSISSIPPI": "MS", "MISSOURI": "MO", "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV",
    "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ", "NEW MEXICO": "NM", "NEW YORK": "NY",
    "NORTH CAROLINA": "NC", "NORTH DAKOTA": "ND", "OHIO": "OH", "OKLAHOMA": "OK", "OREGON": "OR",
    "PENNSYLVANIA": "PA", "RHODE ISLAND": "RI", "SOUTH CAROLINA": "SC", "SOUTH DAKOTA": "SD",
    "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT", "VIRGINIA": "VA",
    "WASHINGTON": "WA", "WEST VIRGINIA": "WV", "WISCONSIN": "WI", "WYOMING": "WY",
}

# Census regions (used as the top level of the Region > State > County drill-down hierarchy)
REGION = {}
for r, states in {
    "Northeast": "CT ME MA NH RI VT NJ NY PA",
    "Midwest": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "South": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX",
    "West": "AZ CO ID MT NV NM UT WY AK CA HI OR WA",
}.items():
    for s in states.split():
        REGION[s] = r

# 48+ NWS event types -> 9 hazard categories (second level of the Category > Event Type hierarchy)
CATEGORY_RULES = [
    ("Tornado", ["Tornado", "Funnel Cloud", "Waterspout"]),
    ("Thunderstorm & Hail", ["Thunderstorm Wind", "Hail", "Lightning", "Heavy Rain", "Dust Devil",
                             "Marine Thunderstorm Wind", "Marine Hail", "Marine Lightning"]),
    ("Flooding", ["Flash Flood", "Flood", "Coastal Flood", "Lakeshore Flood", "Debris Flow"]),
    ("Winter & Cold", ["Winter Storm", "Winter Weather", "Heavy Snow", "Blizzard", "Ice Storm",
                       "Lake-Effect Snow", "Cold/Wind Chill", "Extreme Cold/Wind Chill", "Frost/Freeze",
                       "Freezing Fog", "Sleet", "Avalanche"]),
    ("Heat & Drought", ["Heat", "Excessive Heat", "Extreme Heat", "Drought"]),
    ("Tropical Cyclone", ["Hurricane", "Hurricane (Typhoon)", "Tropical Storm", "Tropical Depression",
                          "Storm Surge/Tide", "Marine Tropical Storm", "Marine Hurricane/Typhoon",
                          "Marine Tropical Depression"]),
    ("Non-Convective Wind", ["High Wind", "Strong Wind", "Marine High Wind", "Marine Strong Wind",
                             "Dust Storm"]),
    ("Wildfire & Smoke", ["Wildfire", "Dense Smoke", "Volcanic Ash", "Volcanic Ashfall"]),
    ("Coastal, Surf & Fog", ["Rip Current", "High Surf", "Sneakerwave", "Astronomical Low Tide",
                             "Seiche", "Tsunami", "Dense Fog", "Marine Dense Fog"]),
]
EVENT_TO_CAT = {e.lower(): c for c, evs in CATEGORY_RULES for e in evs}


def categorise(ev: str) -> str:
    key = str(ev).strip().lower()
    if key in EVENT_TO_CAT:
        return EVENT_TO_CAT[key]
    # keyword fallback for renamed / new types (e.g. NWS 2025 "Extreme Heat" rename)
    for kw, cat in [("heat", "Heat & Drought"), ("flood", "Flooding"), ("snow", "Winter & Cold"),
                    ("cold", "Winter & Cold"), ("tornado", "Tornado"), ("hurricane", "Tropical Cyclone"),
                    ("tropical", "Tropical Cyclone"), ("wind", "Non-Convective Wind"), ("fire", "Wildfire & Smoke")]:
        if kw in key:
            return cat
    return "Coastal, Surf & Fog"


# NOAA damage strings: "10.00K", "1.5M", "2B", "0.00K", "" (blank = not estimated)
DMG_RE = re.compile(r"^\s*([0-9]*\.?[0-9]*)\s*([KMBH]?)\s*$", re.I)
MULT = {"": 1, "H": 1e2, "K": 1e3, "M": 1e6, "B": 1e9}


def parse_damage(s: pd.Series) -> tuple[pd.Series, int]:
    bad = 0
    out = np.full(len(s), np.nan)
    for i, v in enumerate(s.to_numpy()):
        if isinstance(v, str) and v.strip():
            m = DMG_RE.match(v)
            if m:
                num = m.group(1)
                out[i] = (float(num) if num not in ("", ".") else 1.0) * MULT[m.group(2).upper()]
            else:
                bad += 1
    return pd.Series(out, index=s.index), bad


TZ_ABBR = {"EST": -5, "EDT": -4, "CST": -6, "CDT": -5, "MST": -7, "MDT": -6, "PST": -8, "PDT": -7,
           "AKST": -9, "AKDT": -8, "HST": -10, "SST": -11, "AST": -4, "GST": 10, "CHST": 10, "UNK": np.nan}


def tz_offset(z: str) -> float:
    """'CST-6' -> -6, 'EST-5' -> -5, 'GST10' -> 10, 'PDT' -> -7."""
    z = str(z).strip().upper()
    m = re.match(r"^([A-Z]+)(-?\+?\d+)$", z)
    if m:
        return float(m.group(2))
    return TZ_ABBR.get(z, np.nan)


def local_ts(ym: pd.Series, day: pd.Series, hhmm: pd.Series) -> pd.Series:
    hhmm = pd.to_numeric(hhmm, errors="coerce").fillna(0).astype(int)
    s = (ym.astype(int).astype(str) + day.astype(int).astype(str).str.zfill(2)
         + (hhmm // 100).astype(str).str.zfill(2) + (hhmm % 100).astype(str).str.zfill(2))
    return pd.to_datetime(s, format="%Y%m%d%H%M", errors="coerce")


# ---------------------------------------------------------------------------
# 1. Load raw NOAA files
# ---------------------------------------------------------------------------
details = pd.concat([pd.read_csv(latest("details", y), low_memory=False) for y in YEARS], ignore_index=True)
fat = pd.concat([pd.read_csv(latest("fatalities", y), low_memory=False) for y in YEARS], ignore_index=True)
loc = pd.concat([pd.read_csv(latest("locations", y), low_memory=False) for y in YEARS], ignore_index=True)
LOG["raw"] = {"details_rows": len(details), "details_cols": details.shape[1],
              "fatalities_rows": len(fat), "locations_rows": len(loc),
              "files": [latest(k, y).name for k in ("details", "fatalities", "locations") for y in YEARS]}
log("load raw NOAA files", details=details.shape, fatalities=fat.shape, locations=loc.shape)

# Data-quality profile BEFORE cleaning (used in the EDA slides)
LOG["raw_missing_pct"] = (details.isna().mean() * 100).round(1).sort_values(ascending=False).to_dict()

n0 = len(details)
details = details.drop_duplicates(subset="EVENT_ID")
log("drop duplicate EVENT_IDs", removed=n0 - len(details))

# ---------------------------------------------------------------------------
# 2. Geography: keep 50 states + DC, land zones/counties only
# ---------------------------------------------------------------------------
details["STATE"] = details["STATE"].str.strip().str.upper()
non_state = details.loc[~details["STATE"].isin(STATE_ABBR), "STATE"].value_counts()
LOG["dropped_non_state_areas"] = non_state.to_dict()
n0 = len(details)
details = details[details["STATE"].isin(STATE_ABBR)].copy()
log("keep 50 states + DC (drop marine areas & territories)", removed=n0 - len(details),
    examples=", ".join(non_state.index[:6]))
n0 = len(details)
marine = details["CZ_TYPE"].eq("M").sum()
details = details[details["CZ_TYPE"].isin(["C", "Z"])].copy()
log("drop marine-zone records inside state waters", removed=n0 - len(details), marine=int(marine))

# Tile-grid cartogram positions (one equal-size square per state; removes the area bias of a choropleth)
TILE = {"AK": (1, 1), "ME": (12, 1), "WI": (7, 2), "VT": (11, 2), "NH": (12, 2), "WA": (2, 3), "ID": (3, 3),
        "MT": (4, 3), "ND": (5, 3), "MN": (6, 3), "IL": (7, 3), "MI": (8, 3), "NY": (10, 3), "MA": (11, 3),
        "OR": (2, 4), "NV": (3, 4), "WY": (4, 4), "SD": (5, 4), "IA": (6, 4), "IN": (7, 4), "OH": (8, 4),
        "PA": (9, 4), "NJ": (10, 4), "CT": (11, 4), "RI": (12, 4), "CA": (2, 5), "UT": (3, 5), "CO": (4, 5),
        "NE": (5, 5), "MO": (6, 5), "KY": (7, 5), "WV": (8, 5), "VA": (9, 5), "MD": (10, 5), "DE": (11, 5),
        "AZ": (3, 6), "NM": (4, 6), "KS": (5, 6), "AR": (6, 6), "TN": (7, 6), "NC": (8, 6), "SC": (9, 6),
        "DC": (10, 6), "OK": (5, 7), "LA": (6, 7), "MS": (7, 7), "AL": (8, 7), "GA": (9, 7), "HI": (1, 8),
        "TX": (5, 8), "FL": (10, 8)}
details["State Abbr"] = details["STATE"].map(STATE_ABBR)
details["Tile X"] = details["State Abbr"].map(lambda s: TILE[s][0])
details["Tile Y"] = details["State Abbr"].map(lambda s: -TILE[s][1])
details["State"] = details["STATE"].str.title().str.replace("Of Columbia", "of Columbia")
details["Region"] = details["State Abbr"].map(REGION)

# ---------------------------------------------------------------------------
# 3. Resolve every record to a county FIPS
#    C = county record  -> FIPS = state*1000 + CZ_FIPS
#    Z = NWS forecast zone -> look up counties in the NWS zone-county correlation file;
#        multi-county zones are assigned to their most populous county (documented assumption)
# ---------------------------------------------------------------------------
census19 = pd.read_csv(RAW / "co-est2019-alldata.csv", encoding="latin-1", dtype={"STATE": str, "COUNTY": str})
census25 = pd.read_csv(RAW / "co-est2025-alldata.csv", encoding="latin-1", dtype={"STATE": str, "COUNTY": str})
for c in (census19, census25):
    c["FIPS"] = c["STATE"] + c["COUNTY"]
pop_cols19 = {f"POPESTIMATE{y}": y for y in range(2016, 2020)}
pop_cols25 = {f"POPESTIMATE{y}": y for y in range(2020, 2026)}
cty19 = census19[census19["SUMLEV"] == 50]
cty25 = census25[census25["SUMLEV"] == 50]
pop_long = pd.concat([
    cty19.melt(id_vars=["FIPS", "STNAME", "CTYNAME"], value_vars=list(pop_cols19), var_name="v", value_name="Population"),
    cty25.melt(id_vars=["FIPS", "STNAME", "CTYNAME"], value_vars=list(pop_cols25), var_name="v", value_name="Population"),
])
pop_long["Year"] = pop_long["v"].str[-4:].astype(int)
pop_long = pop_long.drop(columns="v")

# Connecticut replaced its 8 counties with 9 planning regions in the Census 2022+ vintages, but NOAA keeps
# reporting the legacy counties. Carry legacy-county populations forward using the statewide growth rate.
ct_state = census25[(census25["SUMLEV"] == 40) & (census25["STATE"] == "09")]
ct_growth = {y: float(ct_state[f"POPESTIMATE{y}"].iloc[0]) / float(census19[(census19["SUMLEV"] == 40) & (census19["STATE"] == "09")]["POPESTIMATE2019"].iloc[0]) for y in range(2020, 2026)}
ct_legacy = cty19[cty19["STATE"] == "09"]
ct_rows = [{"FIPS": r.FIPS, "STNAME": r.STNAME, "CTYNAME": r.CTYNAME, "Year": y,
            "Population": round(r.POPESTIMATE2019 * g)} for r in ct_legacy.itertuples() for y, g in ct_growth.items()]
pop_long = pd.concat([pop_long[~((pop_long["FIPS"].str[:2] == "09") & (pop_long["Year"] >= 2020))],
                      pd.DataFrame(ct_rows)], ignore_index=True)
log("Connecticut: legacy counties carried forward 2020-2025 (planning-region change)", rows=len(ct_rows))

county_pop_avg = pop_long.groupby("FIPS")["Population"].mean()
county_name = pop_long.drop_duplicates("FIPS", keep="last").set_index("FIPS")["CTYNAME"]

bp = pd.read_csv(RAW / "nws_zone_county_bp16ap26.dbx", sep="|", header=None, dtype=str,
                 names=["STATE", "ZONE", "CWA", "NAME", "STATE_ZONE", "COUNTY", "FIPS", "TIME_ZONE",
                        "FE_AREA", "LAT", "LON"])
bp["pop"] = bp["FIPS"].map(county_pop_avg).fillna(0)
bp["n_cty"] = bp.groupby("STATE_ZONE")["FIPS"].transform("nunique")
zone_primary = bp.sort_values("pop", ascending=False).drop_duplicates("STATE_ZONE").set_index("STATE_ZONE")
zone_lat = zone_primary["LAT"].astype(float)
zone_lon = zone_primary["LON"].astype(float)

details["CZ_FIPS"] = pd.to_numeric(details["CZ_FIPS"], errors="coerce").astype("Int64")
details["STATE_FIPS"] = pd.to_numeric(details["STATE_FIPS"], errors="coerce").astype("Int64")
is_c = details["CZ_TYPE"].eq("C")
details["County FIPS"] = np.where(
    is_c, details["STATE_FIPS"].astype(str).str.zfill(2) + details["CZ_FIPS"].astype(str).str.zfill(3), None)
zkey = details["State Abbr"] + details["CZ_FIPS"].astype(str).str.zfill(3)   # NWS key, e.g. "TX213"
details.loc[~is_c, "County FIPS"] = zkey[~is_c].map(zone_primary["FIPS"])
details["Zone Counties"] = np.where(is_c, 1, zkey.map(zone_primary["n_cty"]).fillna(0)).astype(int)
unmatched_z = int(details.loc[~is_c, "County FIPS"].isna().sum())

# Fallback for zones renumbered since the event (the NWS file is the 2026 edition): match the zone NAME
# to a county name in the same state, e.g. "INLAND BRYAN" -> Bryan County, GA
DIRS = r"^(?:INLAND|COASTAL|NORTHERN|SOUTHERN|EASTERN|WESTERN|CENTRAL|NORTHEAST|NORTHWEST|SOUTHEAST|SOUTHWEST|" \
       r"UPPER|LOWER|NORTH|SOUTH|EAST|WEST|NE|NW|SE|SW|N|S|E|W|MOUNTAINS OF|MOUNTAINOUS|HIGHER ELEVATIONS OF|LOWER ELEVATIONS OF)\s+"


def norm_county(s: pd.Series) -> pd.Series:
    s = s.fillna("").str.upper().str.split("/").str[0].str.replace(r"\(.*?\)", "", regex=True)
    s = s.str.replace(r"\b(COUNTY|PARISH|BOROUGH|CENSUS AREA|CITY AND BOROUGH|MUNICIPALITY)\b", "", regex=True)
    s = s.str.replace(r"\bST\.?\s", "SAINT ", regex=True).str.replace(r"[^A-Z ]", "", regex=True)
    for _ in range(2):
        s = s.str.replace(DIRS, "", regex=True)
    return s.str.split().str.join(" ")


cname = pop_long.drop_duplicates("FIPS")[["FIPS", "STNAME", "CTYNAME"]].copy()
cname["ST"] = cname["STNAME"].str.upper().map(STATE_ABBR)
cname["key"] = cname["ST"] + "|" + norm_county(cname["CTYNAME"])
name_lookup = cname.drop_duplicates("key").set_index("key")["FIPS"]
need = (~is_c) & details["County FIPS"].isna()
nkey = details["State Abbr"] + "|" + norm_county(details["CZ_NAME"])
details.loc[need, "County FIPS"] = nkey[need].map(name_lookup)
details.loc[need & details["County FIPS"].notna(), "Zone Counties"] = 1
log("resolve forecast zones to counties", zone_records=int((~is_c).sum()), unmatched_by_code=unmatched_z,
    recovered_by_name=int((need & details["County FIPS"].notna()).sum()),
    still_unmatched=int(details.loc[~is_c, "County FIPS"].isna().sum()),
    multi_county_zone_records=int((details["Zone Counties"] > 1).sum()))
LOG["unmatched_zone_examples"] = details.loc[(~is_c) & details["County FIPS"].isna(), "CZ_NAME"].value_counts().head(15).to_dict()
# Alaska boroughs re-drawn in 2019 (Valdez-Cordova 02261 -> 02063 + 02066): map to the larger successor
details.loc[details["County FIPS"].eq("02261"), "County FIPS"] = "02063"
details["County"] = details["County FIPS"].map(county_name)
miss_cty = details["County"].isna() & details["County FIPS"].notna()
details.loc[miss_cty, "County"] = details.loc[miss_cty, "CZ_NAME"].str.title() + " (unmatched)"
details["County"] = details["County"].fillna(details["CZ_NAME"].str.title() + " (zone)")
log("county names attached from Census", unmatched_fips=int(miss_cty.sum()))

# ---------------------------------------------------------------------------
# 4. Time: build proper timestamps, standardise time zones to UTC, derive duration
# ---------------------------------------------------------------------------
details["Begin Local"] = local_ts(details["BEGIN_YEARMONTH"], details["BEGIN_DAY"], details["BEGIN_TIME"])
details["End Local"] = local_ts(details["END_YEARMONTH"], details["END_DAY"], details["END_TIME"])
LOG["timezones_raw"] = details["CZ_TIMEZONE"].value_counts().to_dict()
details["UTC Offset"] = details["CZ_TIMEZONE"].map(tz_offset)
details["Begin UTC"] = details["Begin Local"] - pd.to_timedelta(details["UTC Offset"], unit="h")
dur = (details["End Local"] - details["Begin Local"]).dt.total_seconds() / 3600
bad_dur = (dur < 0) | (dur > 24 * 31)
details["Duration Hours"] = dur.where(~bad_dur)
log("timestamps + UTC standardisation", tz_codes=len(LOG["timezones_raw"]),
    unparsed_tz=int(details["UTC Offset"].isna().sum()),
    durations_set_null=int(bad_dur.sum()))
details["Year"] = details["Begin Local"].dt.year
details["Month"] = details["Begin Local"].dt.month
details["Begin Date"] = details["Begin Local"].dt.normalize()
details["Hour (local)"] = details["Begin Local"].dt.hour
details["Weekday"] = details["Begin Local"].dt.day_name()
details["Season"] = details["Month"].map({12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring",
                                          5: "Spring", 6: "Summer", 7: "Summer", 8: "Summer", 9: "Autumn",
                                          10: "Autumn", 11: "Autumn"})

# ---------------------------------------------------------------------------
# 5. Impacts: parse damage strings, inflation-adjust to 2025 dollars, human toll
# ---------------------------------------------------------------------------
details["Property Damage (nominal)"], bad_p = parse_damage(details["DAMAGE_PROPERTY"])
details["Crop Damage (nominal)"], bad_c = parse_damage(details["DAMAGE_CROPS"])
details["Damage Estimated"] = details["DAMAGE_PROPERTY"].notna() | details["DAMAGE_CROPS"].notna()
log("parse damage strings (K/M/B suffixes)", unparseable_property=bad_p, unparseable_crop=bad_c,
    property_blank_pct=round(details["DAMAGE_PROPERTY"].isna().mean() * 100, 1))

cpi = pd.read_csv(RAW / "cpi_u_cpiaucsl.csv")
cpi.columns = ["date", "cpi"]
cpi["Year"] = pd.to_datetime(cpi["date"]).dt.year
cpi_y = cpi.groupby("Year")["cpi"].mean()
infl = cpi_y[2025] / cpi_y
details["CPI Factor"] = details["Year"].map(infl)
details["Property Damage"] = (details["Property Damage (nominal)"] * details["CPI Factor"]).round(0)
details["Crop Damage"] = (details["Crop Damage (nominal)"] * details["CPI Factor"]).round(0)
details["Total Damage"] = details[["Property Damage", "Crop Damage"]].sum(axis=1, min_count=1)
log("inflation-adjust damage to 2025 USD with annual CPI-U", factor_2016=round(float(infl[2016]), 3))

for c in ["INJURIES_DIRECT", "INJURIES_INDIRECT", "DEATHS_DIRECT", "DEATHS_INDIRECT"]:
    details[c] = pd.to_numeric(details[c], errors="coerce").fillna(0).astype(int)
details["Deaths"] = details["DEATHS_DIRECT"] + details["DEATHS_INDIRECT"]
details["Injuries"] = details["INJURIES_DIRECT"] + details["INJURIES_INDIRECT"]
details["Casualties"] = details["Deaths"] + details["Injuries"]

# Outlier review: single events > $5B are real (hurricanes Harvey, Ian, Helene...) -> kept, but flagged
details["Billion-Dollar Event"] = details["Total Damage"].fillna(0) >= 1e9
top = details.nlargest(8, "Total Damage")[["EVENT_TYPE", "State", "Year", "Total Damage"]]
LOG["top_damage_events"] = top.assign(**{"Total Damage": top["Total Damage"].round(-6)}).to_dict("records")
log("outlier review: billion-dollar records kept & flagged", n=int(details["Billion-Dollar Event"].sum()))

# ---------------------------------------------------------------------------
# 6. Hazard taxonomy, magnitude semantics, tornado scale
# ---------------------------------------------------------------------------
details["Event Type"] = details["EVENT_TYPE"].str.strip()
details["Hazard Category"] = details["Event Type"].map(categorise)
LOG["event_types"] = details.groupby(["Hazard Category", "Event Type"]).size().reset_index(name="n").to_dict("records")

# MAGNITUDE means different things: hail = inches, wind = knots (EG = estimated gust, MG = measured gust...)
mt = details["MAGNITUDE_TYPE"].fillna("")
details["Magnitude"] = pd.to_numeric(details["MAGNITUDE"], errors="coerce")
details["Magnitude Unit"] = np.select(
    [details["Event Type"].eq("Hail"), mt.isin(["EG", "MG", "ES", "MS"])], ["inches (hail)", "knots (wind)"], "n/a")
details.loc[details["Magnitude Unit"].eq("n/a"), "Magnitude"] = np.nan
details["Wind Gust Source"] = mt.map({"EG": "Estimated", "ES": "Estimated", "MG": "Measured", "MS": "Measured"})

ef = details["TOR_F_SCALE"].fillna("").str.upper().str.strip()
details["Tornado Rating"] = ef.where(ef.str.match(r"^EF[0-5U]$"), None).replace({"EFU": "EF-Unknown"})
details["Tornado Length (mi)"] = pd.to_numeric(details["TOR_LENGTH"], errors="coerce")
details["Tornado Width (yd)"] = pd.to_numeric(details["TOR_WIDTH"], errors="coerce")
details["Flood Cause"] = details["FLOOD_CAUSE"]
details["Report Source"] = details["SOURCE"].str.strip().str.title()

# ---------------------------------------------------------------------------
# 7. Coordinates: validate, back-fill from the LOCATIONS file, then from zone centroids
# ---------------------------------------------------------------------------
for c in ["BEGIN_LAT", "BEGIN_LON", "END_LAT", "END_LON"]:
    details[c] = pd.to_numeric(details[c], errors="coerce")
valid = details["BEGIN_LAT"].between(17, 72) & details["BEGIN_LON"].between(-180, -64)
details.loc[~valid, ["BEGIN_LAT", "BEGIN_LON"]] = np.nan
miss0 = details["BEGIN_LAT"].isna().mean()
loc1 = loc.sort_values("LOCATION_INDEX").drop_duplicates("EVENT_ID").set_index("EVENT_ID")
fill = details["BEGIN_LAT"].isna()
details.loc[fill, "BEGIN_LAT"] = details.loc[fill, "EVENT_ID"].map(loc1["LATITUDE"])
details.loc[fill, "BEGIN_LON"] = details.loc[fill, "EVENT_ID"].map(loc1["LONGITUDE"])
details["Coord Source"] = np.where(fill & details["BEGIN_LAT"].notna(), "Locations file",
                                   np.where(details["BEGIN_LAT"].notna(), "Event record", None))
fill2 = details["BEGIN_LAT"].isna() & ~is_c.reindex(details.index)
details.loc[fill2, "BEGIN_LAT"] = zkey[fill2].map(zone_lat)
details.loc[fill2, "BEGIN_LON"] = zkey[fill2].map(zone_lon)
details.loc[fill2 & details["BEGIN_LAT"].notna(), "Coord Source"] = "Zone centroid"
details["Coord Source"] = details["Coord Source"].fillna("None")
details["Location Points"] = details["EVENT_ID"].map(loc.groupby("EVENT_ID").size()).fillna(0).astype(int)
log("coordinates validated & back-filled", missing_before_pct=round(miss0 * 100, 1),
    missing_after_pct=round(details["BEGIN_LAT"].isna().mean() * 100, 1),
    filled_from_locations=int((details["Coord Source"] == "Locations file").sum()),
    filled_from_zone_centroid=int((details["Coord Source"] == "Zone centroid").sum()))

# ---------------------------------------------------------------------------
# 8. Unstructured text: mine EVENT_NARRATIVE for impact keywords
# ---------------------------------------------------------------------------
narr = (details["EVENT_NARRATIVE"].fillna("") + " " + details["EPISODE_NARRATIVE"].fillna("")).str.lower()
details["Mentions Power Outage"] = narr.str.contains(r"power outage|without power|power lines? (?:down|were down)|lost power")
details["Mentions Water Rescue"] = narr.str.contains(r"water rescue|swift ?water|rescued from|high water rescue")
details["Mentions Vehicle"] = narr.str.contains(r"\bvehicle|\bcar\b|\btruck|motorist|drove|driving")
details["Mentions Mobile Home"] = narr.str.contains(r"mobile home|manufactured home|trailer home")
details["Mentions School"] = narr.str.contains(r"\bschool")
details["Narrative Words"] = details["EVENT_NARRATIVE"].fillna("").str.split().str.len()
log("narrative text mining (5 keyword flags)", power=int(details["Mentions Power Outage"].sum()),
    rescue=int(details["Mentions Water Rescue"].sum()))

# ---------------------------------------------------------------------------
# 9. Join: El Nino / La Nina phase (ONI centred 3-month season)
# ---------------------------------------------------------------------------
oni = pd.read_csv(RAW / "oni.ascii.txt", sep=r"\s+")
season_mid = {"DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4, "AMJ": 5, "MJJ": 6, "JJA": 7, "JAS": 8,
              "ASO": 9, "SON": 10, "OND": 11, "NDJ": 12}
oni["Month"] = oni["SEAS"].map(season_mid)
oni = oni.rename(columns={"YR": "Year", "ANOM": "ONI"})[["Year", "Month", "ONI"]]
details = details.merge(oni, on=["Year", "Month"], how="left")
details["ENSO Phase"] = np.select([details["ONI"] >= 0.5, details["ONI"] <= -0.5], ["El Nino", "La Nina"], "Neutral")
log("join ONI -> ENSO phase", unmatched=int(details["ONI"].isna().sum()))

# ---------------------------------------------------------------------------
# 10. Join: population (county-year and state-year) for per-capita rates
# ---------------------------------------------------------------------------
pop_map = pop_long.set_index(["FIPS", "Year"])["Population"]
details["County Population"] = pd.Series(list(zip(details["County FIPS"], details["Year"]))).map(pop_map).to_numpy()
st_pop = (census19[census19["SUMLEV"] == 40].melt(id_vars="STNAME", value_vars=list(pop_cols19)))
st_pop = pd.concat([st_pop, census25[census25["SUMLEV"] == 40].melt(id_vars="STNAME", value_vars=list(pop_cols25))])
st_pop["Year"] = st_pop["variable"].str[-4:].astype(int)
st_pop_avg = st_pop.groupby("STNAME")["value"].mean()
details["State Population (avg)"] = details["State"].map(st_pop_avg)
log("join Census population", county_pop_missing=int(details["County Population"].isna().sum()),
    state_pop_missing=int(details["State Population (avg)"].isna().sum()))

# ---------------------------------------------------------------------------
# 11. Join: FEMA federal disaster declarations (county-year)
# ---------------------------------------------------------------------------
fema = pd.read_csv(RAW / "fema_declarations.csv", dtype={"fipsStateCode": str, "fipsCountyCode": str})
WEATHER_INC = {"Severe Storm", "Severe Storm(s)", "Flood", "Hurricane", "Tornado", "Severe Ice Storm",
               "Snowstorm", "Winter Storm", "Coastal Storm", "Typhoon", "Tropical Storm", "Mud/Landslide",
               "Freezing", "Fire"}
fema["incidentBeginDate"] = pd.to_datetime(fema["incidentBeginDate"], utc=True, errors="coerce")
fema["Year"] = fema["incidentBeginDate"].dt.year
fema = fema[fema["declarationType"].isin(["DR", "EM"]) & fema["incidentType"].isin(WEATHER_INC)
            & fema["Year"].isin(YEARS) & fema["fipsCountyCode"].ne("000")]
fema["FIPS"] = fema["fipsStateCode"].str.zfill(2) + fema["fipsCountyCode"].str.zfill(3)
fema["declarationDate"] = pd.to_datetime(fema["declarationDate"], utc=True, errors="coerce")
fema["Days to Declaration"] = (fema["declarationDate"] - fema["incidentBeginDate"]).dt.days
fema_cy = fema.groupby(["FIPS", "Year"]).agg(
    **{"Federal Declarations": ("disasterNumber", "nunique"),
       "Major Disaster Declarations": ("declarationType", lambda s: int((s == "DR").sum())),
       "Median Days to Declaration": ("Days to Declaration", "median")}).reset_index()
log("FEMA weather declarations 2016-2025 (county level)", rows=len(fema), county_years=len(fema_cy))
k = pd.Series(list(zip(details["County FIPS"], details["Year"])))
details["County Declared That Year"] = k.map(fema_cy.set_index(["FIPS", "Year"])["Federal Declarations"]).fillna(0).gt(0).to_numpy()

# ---------------------------------------------------------------------------
# 12. Final event table (MAIN dataset)
# ---------------------------------------------------------------------------
details = details.rename(columns={"EVENT_ID": "Event ID", "EPISODE_ID": "Episode ID", "WFO": "NWS Office",
                                  "BEGIN_LAT": "Latitude", "BEGIN_LON": "Longitude",
                                  "END_LAT": "End Latitude", "END_LON": "End Longitude",
                                  "CZ_TYPE": "Zone Type", "CZ_NAME": "Zone Name"})
details["Zone Type"] = details["Zone Type"].map({"C": "County", "Z": "Forecast Zone"})
details = details[details["Year"].isin(YEARS)]
events_cols = [
    "Event ID", "Episode ID", "Begin Local", "Begin UTC", "Begin Date", "Year", "Month", "Season", "Weekday",
    "Hour (local)", "Duration Hours", "Region", "State", "State Abbr", "Tile X", "Tile Y", "County", "County FIPS", "Zone Type",
    "Zone Name", "Zone Counties", "NWS Office", "Hazard Category", "Event Type", "Magnitude", "Magnitude Unit",
    "Wind Gust Source", "Tornado Rating", "Tornado Length (mi)", "Tornado Width (yd)", "Flood Cause",
    "Report Source", "Latitude", "Longitude", "End Latitude", "End Longitude", "Coord Source", "Location Points",
    "DEATHS_DIRECT", "DEATHS_INDIRECT", "INJURIES_DIRECT", "INJURIES_INDIRECT", "Deaths", "Injuries",
    "Casualties", "Property Damage", "Crop Damage", "Total Damage", "Property Damage (nominal)",
    "Damage Estimated", "Billion-Dollar Event", "ONI", "ENSO Phase", "County Population",
    "State Population (avg)", "County Declared That Year", "Mentions Power Outage", "Mentions Water Rescue",
    "Mentions Vehicle", "Mentions Mobile Home", "Mentions School", "Narrative Words",
]
events = details[events_cols].rename(columns={
    "DEATHS_DIRECT": "Deaths Direct", "DEATHS_INDIRECT": "Deaths Indirect",
    "INJURIES_DIRECT": "Injuries Direct", "INJURIES_INDIRECT": "Injuries Indirect"})
for c in ["Damage Estimated", "Billion-Dollar Event", "County Declared That Year", "Mentions Power Outage",
          "Mentions Water Rescue", "Mentions Vehicle", "Mentions Mobile Home", "Mentions School"]:
    events[c] = events[c].astype(int)
events["Month Name"] = pd.to_datetime(events["Month"], format="%m").dt.strftime("%b")
events["Begin Local"] = events["Begin Local"].dt.strftime("%Y-%m-%d %H:%M:%S")
events["Begin UTC"] = events["Begin UTC"].dt.strftime("%Y-%m-%d %H:%M:%S")
events["Begin Date"] = events["Begin Date"].dt.strftime("%Y-%m-%d")
events["Event ID"] = events["Event ID"].astype(int)
events["Episode ID"] = pd.to_numeric(events["Episode ID"], errors="coerce").astype("Int64")
for c in ["Latitude", "Longitude", "End Latitude", "End Longitude"]:
    events[c] = events[c].round(4)
for c in ["Duration Hours", "ONI"]:
    events[c] = events[c].round(2)
events.to_csv(OUT / "storm_events.csv", index=False)
log("FINAL storm_events", rows=len(events), cols=events.shape[1])

# Tornado tracks: two rows per tornado (touch-down -> lift-off) so Tableau can draw paths
tor = events[(events["Event Type"] == "Tornado") & events["Latitude"].notna()].copy()
tor["End Latitude"] = tor["End Latitude"].where(tor["End Latitude"].between(17, 72), tor["Latitude"])
tor["End Longitude"] = tor["End Longitude"].where(tor["End Longitude"].between(-180, -64), tor["Longitude"])
keep = ["Event ID", "Year", "Month", "Begin Date", "Region", "State", "County", "Tornado Rating",
        "Tornado Length (mi)", "Tornado Width (yd)", "Deaths", "Injuries", "Total Damage", "ENSO Phase", "Hour (local)"]
start = tor[keep + ["Latitude", "Longitude"]].assign(Point=0)
end = tor[keep + ["End Latitude", "End Longitude"]].rename(columns={"End Latitude": "Latitude", "End Longitude": "Longitude"}).assign(Point=1)
tracks = pd.concat([start, end]).sort_values(["Event ID", "Point"])
tracks["Tornado Rating"] = tracks["Tornado Rating"].fillna("EF-Unknown")
tracks.to_csv(OUT / "tornado_tracks.csv", index=False)
log("FINAL tornado_tracks", tornadoes=len(tor), rows=len(tracks))

# ---------------------------------------------------------------------------
# 13. Fatalities table (person level) joined to its parent event
# ---------------------------------------------------------------------------
fat = fat.drop_duplicates("FATALITY_ID")
fat = fat.merge(events[["Event ID", "Year", "Month", "Region", "State", "State Abbr", "County", "Hazard Category",
                        "Event Type", "ENSO Phase"]], left_on="EVENT_ID", right_on="Event ID", how="inner")
fat["Fatality Type"] = fat["FATALITY_TYPE"].map({"D": "Direct", "I": "Indirect"})
fat["Age"] = pd.to_numeric(fat["FATALITY_AGE"], errors="coerce")
fat.loc[~fat["Age"].between(0, 110), "Age"] = np.nan
fat["Age Group"] = pd.cut(fat["Age"], [-1, 4, 14, 24, 34, 44, 54, 64, 74, 84, 200],
                          labels=["0-4", "5-14", "15-24", "25-34", "35-44", "45-54", "55-64", "65-74", "75-84", "85+"]
                          ).astype(object).where(fat["Age"].notna(), "Unknown").astype(str)
AGE_ORDER = {g: i for i, g in enumerate(["0-4", "5-14", "15-24", "25-34", "35-44", "45-54", "55-64", "65-74", "75-84", "85+", "Unknown"])}
fat["Age Order"] = fat["Age Group"].map(AGE_ORDER)
fat["Sex"] = fat["FATALITY_SEX"].map({"M": "Male", "F": "Female"}).fillna("Unknown")
LOC_CODES = {"BF": "Ball Field", "BO": "Boating", "BU": "Business", "CA": "Camping", "CH": "Church",
             "EQ": "Heavy Equipment/Construction", "GF": "Golfing", "IW": "In Water", "LS": "Long Span Roof",
             "MH": "Mobile/Trailer Home", "OT": "Other", "OU": "Outside/Open Areas", "PH": "Permanent Home",
             "PS": "Permanent Structure", "SC": "School", "TE": "Telephone", "UT": "Under Tree",
             "VE": "Vehicle/Towed Trailer", "UN": "Unknown"}
locn = fat["FATALITY_LOCATION"].fillna("Unknown").str.strip()
fat["Death Location"] = locn.map(LOC_CODES).fillna(locn.str.title())
fat["Death Location"] = fat["Death Location"].replace({"Vehicle And/Or Towed Trailer": "Vehicle/Towed Trailer",
                                                       "Mobile/Trailer Home": "Mobile/Trailer Home"})
LOC_GROUP = {"Vehicle/Towed Trailer": "In a vehicle", "In Water": "In water / boating", "Boating": "In water / boating",
             "Permanent Home": "At home (permanent)", "Mobile/Trailer Home": "Mobile / trailer home",
             "Outside/Open Areas": "Outdoors", "Under Tree": "Outdoors", "Golfing": "Outdoors",
             "Ball Field": "Outdoors", "Camping": "Outdoors"}
fat["Location Group"] = fat["Death Location"].map(LOC_GROUP).fillna("Other / unknown")
fat["State Population (avg)"] = fat["State"].map(st_pop_avg)
fatalities = fat[["FATALITY_ID", "Event ID", "Fatality Type", "Age", "Age Group", "Age Order", "Sex", "Death Location",
                  "Location Group", "Year", "Month", "Region", "State", "State Abbr", "County", "Hazard Category",
                  "Event Type", "ENSO Phase", "State Population (avg)"]].rename(columns={"FATALITY_ID": "Fatality ID"})
fatalities.to_csv(OUT / "storm_fatalities.csv", index=False)
LOG["fatality_locations"] = fat["Death Location"].value_counts().to_dict()
log("FINAL storm_fatalities", rows=len(fatalities), age_missing_pct=round(fatalities["Age"].isna().mean() * 100, 1))

# ---------------------------------------------------------------------------
# 14. County x year panel (damage vs federal declarations) for the response-gap dashboard
# ---------------------------------------------------------------------------
ev_c = events.dropna(subset=["County FIPS"])
cy = ev_c.groupby(["County FIPS", "Year"]).agg(
    Events=("Event ID", "count"), Deaths=("Deaths", "sum"), Injuries=("Injuries", "sum"),
    **{"Total Damage": ("Total Damage", "sum"), "Flood Events": ("Hazard Category", lambda s: int((s == "Flooding").sum())),
       "Top Hazard": ("Hazard Category", lambda s: s.value_counts().idxmax())}).reset_index()
grid = pop_long.rename(columns={"FIPS": "County FIPS"})
grid = grid[grid["Year"].isin(YEARS)]
cy = grid.merge(cy, on=["County FIPS", "Year"], how="left")
cy = cy.merge(fema_cy.rename(columns={"FIPS": "County FIPS"}), on=["County FIPS", "Year"], how="left")
for c in ["Events", "Deaths", "Injuries", "Total Damage", "Flood Events", "Federal Declarations",
          "Major Disaster Declarations"]:
    cy[c] = cy[c].fillna(0)
cy["Top Hazard"] = cy["Top Hazard"].fillna("No recorded events")
cy["State"] = cy["STNAME"]
cy["State Abbr"] = cy["State"].str.upper().map(STATE_ABBR)
cy["Region"] = cy["State Abbr"].map(REGION)
cy["County"] = cy["CTYNAME"]
cy["County Label"] = cy["County"].str.replace(" County", "", regex=False) + ", " + cy["State Abbr"]
cy["Declared"] = np.where(cy["Federal Declarations"] > 0, "Federal declaration", "No declaration")
cy = cy.drop(columns=["STNAME", "CTYNAME"])
cy = cy[cy["State Abbr"].notna()]
cy.to_csv(OUT / "county_year_panel.csv", index=False)
log("FINAL county_year_panel", rows=len(cy), counties=cy["County FIPS"].nunique())

# ---------------------------------------------------------------------------
# 15. Data dictionary + post-cleaning profile
# ---------------------------------------------------------------------------
LOG["final_missing_pct"] = (events.isna().mean() * 100).round(1).to_dict()
LOG["final_shapes"] = {"storm_events": list(events.shape), "storm_fatalities": list(fatalities.shape),
                       "county_year_panel": list(cy.shape)}
(OUT / "cleaning_log.json").write_text(json.dumps(LOG, indent=2, default=str))
print("done")
