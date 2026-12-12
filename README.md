# Storm Toll: CS 366 Data Visualization semester project (Fall 2026)

A decade of U.S. severe-weather impact (2016-2025), from NOAA Storm Events joined with six other public datasets, shown in five linked Tableau dashboards (19 visualizations) built for expert analysts: radial 24-hour heatmap, parallel sets, parallel coordinates, county treemap, seriated co-occurrence matrix and force-directed episode network, alongside maps, calendar and distribution views.

## Deliverables (`deliverables/`)
| File | Task |
|---|---|
| `Task2_Dataset_EDA_StormToll.pptx` | Task 2: dataset, complexity, pre-processing, EDA, task abstraction (due 13 Dec) |
| `Storm_Toll_Dashboards.twbx` | Task 3: packaged Tableau workbook (Start Here + 5 dashboards, data included) |
| `Final_Presentation_StormToll.pptx` | Task 3: 10-minute presentation (speaker notes on the demo slides) |
| `Project_Report_StormToll_LaTeX_Overleaf.zip` | Report in the official IEEE VGTC journal template: upload to Overleaf, compile `storm_toll_report.tex` (pdfLaTeX + BibTeX) |
| `Project_Report_StormToll.pdf` | The compiled VGTC report (Tectonic build of the same source) |
| `Project_Report_StormToll.docx` | Same report as a two-column Word version |
| `Demo_Script.md` | Who says what, and which clicks to make, minute by minute |

## Before submitting: fill in the team
Create `team.json` in this folder, then rebuild (commands below):
```json
{"group": "Your group name", "members": ["Ahmed Ashraf (532687)", "Name 2 (CMS)", "Name 3 (CMS)", "Name 4 (CMS)"]}
```
The workbook's Start Here page and page-owner labels are set in `pipeline/03_build_workbook.py` (search for `[name]`).

## Reproduce
```
python pipeline/01_build_dataset.py     # raw -> data/clean (about 4 min), log in data/clean/cleaning_log.json
python pipeline/01b_fema_and_classes.py # FEMA declarations table and bivariate classes
python pipeline/01c_expert_tables.py    # geometry for the radial clock, parallel sets, state profiles, lift matrix, network, share-flow bars (needs scipy, networkx)
python pipeline/01d_view_stats.py       # statistics quoted on the charts and in the text (calendar weeks, annotations, V10, V12, V15) -> view_stats.json
python pipeline/01e_county_sensitivity.py  # zone -> county rule vs a population-weighted split -> county_sensitivity.json
python pipeline/02_eda.py               # EDA figures + data/clean/eda_stats.json (every number used in the deliverables)
python pipeline/03_build_workbook.py    # Tableau workbook
python tools/capture_dashboards.py      # dashboard screenshots (Tableau must be installed)
python pipeline/04_build_decks.py       # both PowerPoint decks
python pipeline/05_build_report.py      # LaTeX + Word report
python tools/compile_vgtc.py report/latex storm_toll_report.tex deliverables/Project_Report_StormToll.pdf   # PDF via Tectonic
```
Install the Python packages with `pip install -r requirements.txt` (Python 3.12). The PDF step needs Tectonic (put `tectonic.exe` in `tools/tectonic/` or set `TECTONIC`); Tectonic runs XeTeX, so the script compiles a scratch copy whose `vgtc.cls` gains a XeTeX graphics branch. The submitted LaTeX zip keeps the unmodified template and compiles with pdfLaTeX + BibTeX on Overleaf.
The data files are not in this repository: `data/raw/` is about 170 MB and the cleaned CSVs in `data/clean/` go up to 220 MB each. To rebuild, download the raw files into `data/raw/` from NOAA Storm Events (details, fatalities and locations, 2016-2025), Census county population estimates, OpenFEMA disaster declarations, CPC ONI, the NWS zone-county file and FRED CPI-U (all downloaded 29 Nov 2026), then run the pipeline. `data/SOURCES.csv` lists every raw file with its URL, size and SHA-256 (`python tools/make_source_manifest.py` regenerates it); NOAA revises recent years, so a new download of 2024-2025 will not match the hashes. The packaged workbook in `deliverables/` already contains the data Tableau needs.

## Design notes
- Course rules applied: What-Why-How for every view, expressiveness/effectiveness, channel rankings, bar vs line by key type, Gestalt, 4 +/- 1 views per page.
- Idiom by data type (Lectures 15-22): parallel coordinates / parallel sets for multidimensional tables, radial layout for the cyclic hour key, adjacency matrix (seriated) and force-directed node-link for the episode network, treemap for state > county containment.
- Tableau has no radial, parallel-set or network marks, so `01c_expert_tables.py` precomputes polygon/line geometry. Rows keep year, region and ENSO keys so the shared controls still filter. Helper rows are parked at y = 99 (outside fixed axis ranges) instead of NULL, which avoids Tableau's "N nulls" indicator.
- Hazard palette is Okabe-Ito based; `tools/cvd_check.py` confirms min CIELAB distance 17 under deuteranopia, protanopia and tritanopia.
- Parameters are calculated boolean filters that keep their value across pages, but their meaning depends on the table: page 4 (county-year and FEMA tables) has no hazard or ENSO key; V10 shows decade totals (hazard and region only); V11 compares fixed 2016-20 and 2021-25 windows; on page 5 the hazard control keeps V17 rows of that group, V18 links touching it and V19 episodes whose main hazard it is. Each subtitle and the Start Here page state the scope. Start year after end year is read as the swapped range.
- Fixed baselines: the V17 seriation order, the V18 layout and strong-link thresholds (25+ episodes, lift 1.5+) and every number written on a chart are computed from 2016-2025 and labelled as such; selected periods update the observed counts inside that structure.
- Lift = P(A and B) / (P(A) P(B)) over the 90,259 episodes that contain at least one of the 38 retained types. The matrix carries a scaffold row for every cell, so white means never together, lilac 1-4 shared episodes (too few to judge).
- Page 4 measures FEMA declarations, not assistance: no declaration does not mean no aid, and V16 ends at the declaration date.
- County assignment: multi-county forecast zones go to their most populous county; `01e_county_sensitivity.py` shows the county results are robust to a population-weighted split (Spearman 0.99, all 131 gap counties kept).
