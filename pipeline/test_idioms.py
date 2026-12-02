"""Smoke-test advanced idioms: trellis (nested rows), Measure Values dot plot, dumbbell (line + path), median reflines, line size."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from twb_builder import *  # noqa

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "build" / "test"
T.mkdir(parents=True, exist_ok=True)
rows = []
for h in ["Heat", "Flood", "Tornado"]:
    for m in range(1, 13):
        for per in ["A", "B"]:
            rows.append([h, m, per, (m * 7 + len(h) * 3) % 23 + (5 if per == "B" else 0), m * 2.0])
df = pd.DataFrame(rows, columns=["Hazard", "Month", "Period", "Deaths", "Damage"])
df.to_csv(T / "i.csv", index=False)
ds = DataSource("federated.i", "Idioms", "i.csv", [
    Col("Hazard", "string"), Col("Month", "integer", "dimension", "ordinal"), Col("Period", "string"),
    Col("Deaths", "integer", "measure", "quantitative"), Col("Damage", "real", "measure", "quantitative"),
    Col("Share", "real", "measure", "quantitative", formula="SUM([Deaths]) / WINDOW_SUM(SUM([Deaths]))", table_calc="Columns", in_csv=False),
    Col("Deaths Share", "real", "measure", "quantitative", caption="Share of deaths", fmt="p0%",
        formula="SUM([Deaths]) / TOTAL(SUM([Deaths]))", table_calc="Rows", in_csv=False),
    Col("Damage Share", "real", "measure", "quantitative", caption="Share of damage", fmt="p0%",
        formula="SUM([Damage]) / TOTAL(SUM([Damage]))", table_calc="Rows", in_csv=False),
])
N = ds.name
I = lambda c, d="none", t="nk": F(N, c, d, t)  # noqa
SH = I("Share", "usr", "qk")
s1 = Sheet("Trellis", ds, rows=f"({I('Hazard').full} / {SH.full})", cols=I("Month", "none", "ok").full, title="Trellis",
           panes=[Pane(mark="Area", color=I("Hazard"))])
s2 = Sheet("DotPlot", ds, rows=I("Hazard").full, cols=f"[{N}].[Multiple Values]", title="Dot plot",
           extra_fields=[I("Deaths Share", "usr", "qk"), I("Damage Share", "usr", "qk")],
           measure_values=[I("Deaths Share", "usr", "qk"), I("Damage Share", "usr", "qk")],
           panes=[Pane(mark="Circle", color=f"[{N}].[:Measure Names]", mark_size=2)])
DT = I("Deaths", "avg", "qk")
ds.add(Col("Deaths B", "real", "measure", "quantitative", formula="AVG([Deaths])", in_csv=False))
DB = I("Deaths B", "usr", "qk")
s3 = Sheet("Dumbbell", ds, rows=I("Hazard").full, cols=DT.full, title="Dumbbell",
           panes=[Pane(mark="Line", lod=[I("Period")], path=I("Period"), mark_size=2)])
s4 = Sheet("Dumbbell2", ds, rows=I("Hazard").full, cols=f"({DT.full} + {DB.full})", title="Dumbbell dual",
           fold=[(DB.full, "cols")],
           panes=[Pane(mark="Circle"),
                  Pane(mark="Line", lod=[I("Period")], path=I("Period"), mark_size=1.5, pane_id=1, x_axis=DT.full),
                  Pane(mark="Circle", color=I("Period"), mark_size=2, pane_id=2, x_axis=DB.full)])
D2 = I("Damage", "sum", "qk")
s5 = Sheet("Quadrants", ds, rows=DT.full, cols=D2.full, title="Median lines",
           panes=[Pane(mark="Circle", lod=[I("Hazard"), I("Month", "none", "ok")],
                       reflines=[{"axis": DT.full, "value": DT, "formula": "median", "scope": "per-table", "label": "median"},
                                 {"axis": D2.full, "value": D2, "formula": "median", "scope": "per-table", "label": "median"}])])
d = Dash("T", 1600, 860)
for i, n_ in enumerate(["Trellis", "DotPlot", "Dumbbell", "Dumbbell2", "Quadrants"]):
    d.sheet(n_, (i % 3) * 530, (i // 3) * 430, 530, 430)
xml = workbook_xml([ds], {}, [s1, s2, s3, s4, s5], [d], [], active="T")
package(xml, T / "TEST_idioms.twbx", {"i.csv": T / "i.csv"})
(T / "TEST_idioms.twb").write_text(xml, encoding="utf-8")
print("ok")
