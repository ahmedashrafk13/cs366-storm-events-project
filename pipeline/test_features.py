"""Smoke-test the risky Tableau XML features on a tiny synthetic dataset."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from twb_builder import *  # noqa

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "build" / "test"
T.mkdir(parents=True, exist_ok=True)

df = pd.DataFrame([
    ["South", "Texas", "Harris County", 48201, 10, 29.76, -95.37, 1, 0],
    ["South", "Texas", "Harris County", 48201, 10, 30.5, -94.5, 1, 1],
    ["Midwest", "Illinois", "Cook County", 17031, 5, 41.88, -87.63, 2, 0],
    ["Midwest", "Illinois", "Cook County", 17031, 5, 42.3, -87.0, 2, 1],
    ["South", "Oklahoma", "Oklahoma County", 40109, 20, 35.47, -97.52, 3, 0],
    ["South", "Oklahoma", "Oklahoma County", 40109, 20, 36.2, -96.4, 3, 1],
    ["West", "California", "Los Angeles County", 6037, 2, 34.05, -118.24, 4, 0],
    ["West", "California", "Los Angeles County", 6037, 2, 34.5, -117.5, 4, 1],
], columns=["Region", "State", "County", "FIPS", "Value", "Lat", "Lon", "Track", "Point"])
df.to_csv(T / "t.csv", index=False)

ds = DataSource("federated.t", "Test", "t.csv", [
    Col("Region", "string"), Col("State", "string", semantic="[State].[Name]"),
    Col("County", "string", semantic="[County].[Name]"), Col("FIPS", "integer", role="dimension", type="ordinal"),
    Col("Value", "real", role="measure", type="quantitative"),
    Col("Lat", "real", role="measure", type="quantitative", semantic="[Geographical].[Latitude]"),
    Col("Lon", "real", role="measure", type="quantitative", semantic="[Geographical].[Longitude]"),
    Col("Track", "integer", role="dimension", type="ordinal"), Col("Point", "integer", role="dimension", type="ordinal"),
    Col("Calc Rate", "real", role="measure", type="quantitative", formula="SUM([Value]) / 10", in_csv=False, fmt="n#,##0.00"),
], hierarchies={"Geography": ["Region", "State", "County"]})
N = ds.name
params = {"Parameter 1": Param("Parameter 1", "Top N", "integer", 2, rng=(1, 10, 1))}

s1 = Sheet("State Map", ds, rows=gen_lat(N), cols=gen_lon(N), map_view=True, title="State filled map",
           panes=[Pane(mark="Multipolygon", color=F(N, "Calc Rate", "usr", "qk"), lod=[F(N, "State")], geometry=True)])
s2 = Sheet("County Map", ds, rows=gen_lat(N), cols=gen_lon(N), map_view=True, title="County filled map",
           panes=[Pane(mark="Multipolygon", color=F(N, "Value", "sum", "qk"), lod=[F(N, "State"), F(N, "County")], geometry=True)])
s3 = Sheet("Paths", ds, rows=F(N, "Lat", "avg", "qk").full, cols=F(N, "Lon", "avg", "qk").full, map_view=True, title="Paths",
           panes=[Pane(mark="Line", color=F(N, "Region"), lod=[F(N, "Track", "none", "ok")], path=F(N, "Point", "none", "ok"))])
s4 = Sheet("Bars", ds, rows=F(N, "State").full, cols=F(N, "Value", "sum", "qk").full, title="Top-N bars",
           params_used=["Parameter 1"], top_n=(F(N, "State"), F(N, "Value", "sum", "qk"), "[Parameters].[Parameter 1]"),
           sorts=[(F(N, "State"), F(N, "Value", "sum", "qk"), "DESC", "rows")],
           panes=[Pane(mark="Bar", labels=True, text=[F(N, "Value", "sum", "qk")])])
s5 = Sheet("Drill", ds, rows=F(N, "Region").full, cols=F(N, "Value", "sum", "qk").full, title="Drill hierarchy",
           panes=[Pane(mark="Bar")])
d = Dash("Test Dash", 1600, 860)
d.param("Parameter 1", 220, 10, 250, 50, "slider")
d.sheet("State Map", 10, 70, 780, 380)
d.sheet("County Map", 800, 70, 790, 380)
d.sheet("Paths", 10, 460, 520, 390)
d.sheet("Bars", 540, 460, 520, 390)
d.sheet("Drill", 1070, 460, 520, 390)
d2 = Dash("Test Dash 2", 1600, 860)
d2.sheet("Bars", 10, 70, 800, 700)
acts = [filter_action("A1", "click state", "Test Dash", "State Map", exclude="State Map"),
        url_action("A2", "Open NOAA record", "Test Dash", "Bars", "https://www.ncdc.noaa.gov/stormevents/eventdetails.jsp?id=<FIPS>")]
xml = workbook_xml([ds], params, [s1, s2, s3, s4, s5], [d, d2], acts, active="Test Dash", use_map=True)
out = T / "TEST_features.twbx"
package(xml, out, {"t.csv": T / "t.csv"})
(T / "TEST_features.twb").write_text(xml, encoding="utf-8")
print(out)
