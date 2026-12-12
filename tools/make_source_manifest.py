"""Write data/SOURCES.csv: every raw file the pipeline reads, its source, size and SHA-256.

The raw files are not in the repository (about 170 MB). Anyone rebuilding the project can download them from the URLs below
and check the hashes; NOAA revises recent Storm Events years, so a later download of 2024-2025 will differ (the file name's
cYYYYMMDD stamp is the NCEI creation date).
"""
import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
ACCESSED = "2026-11-29"
NCEI = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
SRC = {
    "StormEvents_details": ("NOAA NCEI Storm Events Database, details (1 row per event)", NCEI),
    "StormEvents_fatalities": ("NOAA NCEI Storm Events Database, fatalities (1 row per person)", NCEI),
    "StormEvents_locations": ("NOAA NCEI Storm Events Database, locations (path points)", NCEI),
    "co-est2019-alldata.csv": ("U.S. Census Bureau county population estimates, Vintage 2019 (2010-2019)",
                               "https://www2.census.gov/programs-surveys/popest/datasets/2010-2019/counties/totals/co-est2019-alldata.csv"),
    "co-est2024-alldata.csv": ("U.S. Census Bureau county population estimates, Vintage 2024 (2020-2024)",
                               "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/counties/totals/co-est2024-alldata.csv"),
    "co-est2025-alldata.csv": ("U.S. Census Bureau county population estimates, Vintage 2025 (2020-2025)",
                               "https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/counties/totals/co-est2025-alldata.csv"),
    "fema_declarations.csv": ("OpenFEMA Disaster Declarations Summaries v2",
                              "https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries.csv"),
    "oni.ascii.txt": ("NOAA CPC Oceanic Nino Index (ONI)", "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"),
    "nws_zone_county_bp16ap26.dbx": ("NWS public forecast zone-county correlation file (bp16ap26)",
                                     "https://www.weather.gov/gis/ZoneCounty"),
    "cpi_u_cpiaucsl.csv": ("BLS CPI-U, all urban consumers (CPIAUCSL), via FRED",
                           "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL"),
}

rows = []
for f in sorted(RAW.iterdir()):
    key = next(k for k in SRC if f.name.startswith(k))
    desc, url = SRC[key]
    h = hashlib.sha256(f.read_bytes()).hexdigest()
    rows.append({"file": f.name, "source": desc, "url": url + (f.name if url == NCEI else ""), "bytes": f.stat().st_size,
                 "sha256": h, "accessed": ACCESSED})
out = ROOT / "data" / "SOURCES.csv"
with out.open("w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(out, len(rows), "files", sum(r["bytes"] for r in rows) / 1e6, "MB")
