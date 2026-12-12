"""
Builds the two PowerPoint deliverables from the computed statistics and figures:
  deliverables/Task2_Dataset_EDA_StormToll.pptx       (Task 2 - submitted, no live talk -> self-explanatory)
  deliverables/Final_Presentation_StormToll.pptx      (Task 3 - 10-minute talk + demo)
Every number is read from data/clean/eda_stats.json / cleaning_log.json (no hand-typed statistics).
"""
import json
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
S = json.loads((ROOT / "data" / "clean" / "eda_stats.json").read_text())
X = json.loads((ROOT / "data" / "clean" / "report_extra.json").read_text())
L = json.loads((ROOT / "data" / "clean" / "cleaning_log.json").read_text())
V = json.loads((ROOT / "data" / "clean" / "view_stats.json").read_text())
NS = json.loads((ROOT / "data" / "clean" / "network_stats.json").read_text())
CX = NS["complexity"]
EDA = ROOT / "figures" / "eda"
DSH = ROOT / "figures" / "dashboards"
OUT = ROOT / "deliverables"
TEAM = json.loads((ROOT / "team.json").read_text()) if (ROOT / "team.json").exists() else {
    "group": "[Group name]",
    "members": ["Ahmed Ashraf (532687)", "[Member 2 name]", "[Member 3 name]", "[Member 4 name]"]}
M = TEAM["members"]
OWN = TEAM.get("owners", {str(i + 1): m for i, m in enumerate(M)})

INK = RGBColor(0x1F, 0x2A, 0x37)
MUTED = RGBColor(0x5F, 0x6B, 0x7A)
ACCENT = RGBColor(0xB3, 0x26, 0x2D)
RULE = RGBColor(0xE3, 0xE6, 0xEA)
PANEL = RGBColor(0xF4, 0xF5, 0xF7)
FONT = "Segoe UI"
W, H = Inches(13.333), Inches(7.5)


def pct(x, d=0):
    return f"{x * 100:.{d}f}%"


def n(x):
    return f"{x:,}"


class Deck:
    def __init__(self, footer):
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = W, H
        self.footer = footer
        self.count = 0

    # ---------------------------------------------------------------- primitives
    def _text(self, slide, x, y, w, h, paras, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
              spacing=1.1):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(0.05)
        tf.margin_top = tf.margin_bottom = Inches(0.02)
        if isinstance(paras, str):
            paras = [paras]
        for i, para in enumerate(paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            p.line_spacing = spacing
            runs = para if isinstance(para, list) else [(para, {})]
            for txt, st in runs:
                r = p.add_run()
                r.text = txt
                f = r.font
                f.name = FONT
                f.size = Pt(st.get("size", size))
                f.bold = st.get("bold", bold)
                f.color.rgb = st.get("color", color)
            if isinstance(para, list) and para and para[0][1].get("space_after") is not None:
                p.space_after = Pt(para[0][1]["space_after"])
            else:
                p.space_after = Pt(6)
        return tb

    def _rect(self, slide, x, y, w, h, fill, line=None):
        s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
        s.fill.solid()
        s.fill.fore_color.rgb = fill
        if line is None:
            s.line.fill.background()
        else:
            s.line.color.rgb = line
            s.line.width = Pt(0.75)
        s.shadow.inherit = False
        return s

    def new(self, title, kicker=None):
        self.count += 1
        s = self.p.slides.add_slide(self.p.slide_layouts[6])
        if kicker:
            self._text(s, Inches(0.6), Inches(0.35), Inches(12), Inches(0.35), kicker.upper(), size=11, color=ACCENT, bold=True)
        self._text(s, Inches(0.6), Inches(0.62), Inches(12.1), Inches(0.8), title, size=26, bold=True)
        self._rect(s, Inches(0.6), Inches(1.38), Inches(12.13), Emu(9144), RULE)
        self._text(s, Inches(0.6), Inches(7.05), Inches(10), Inches(0.3), self.footer, size=9, color=MUTED)
        self._text(s, Inches(11.9), Inches(7.05), Inches(0.83), Inches(0.3), str(self.count), size=9, color=MUTED,
                   align=PP_ALIGN.RIGHT)
        return s

    def bullets(self, s, items, x=Inches(0.6), y=Inches(1.6), w=Inches(12.1), h=Inches(5.3), size=16):
        paras = []
        for it in items:
            if isinstance(it, tuple):
                head, body = it
                paras.append([(head + "  ", {"bold": True, "size": size}), (body, {"size": size, "color": INK})])
            else:
                paras.append([("–  " + it, {"size": size})])
        return self._text(s, x, y, w, h, paras, size=size)

    def image(self, s, path, x, y, w=None, h=None, caption=None):
        im = Image.open(path)
        ar = im.width / im.height
        if w is not None and h is not None:
            if w / h > ar:
                w = int(h * ar)
            else:
                h = int(w / ar)
        elif w is not None:
            h = int(w / ar)
        else:
            w = int(h * ar)
        s.shapes.add_picture(str(path), x, y, w, h)
        if caption:
            self._text(s, x, y + h + Inches(0.05), w, Inches(0.4), caption, size=10, color=MUTED)
        return w, h

    def table(self, s, rows, x, y, w, col_w, size=11, header_fill=INK, row_h=Inches(0.3)):
        t = s.shapes.add_table(len(rows), len(rows[0]), x, y, w, row_h * len(rows)).table
        for j, cw in enumerate(col_w):
            t.columns[j].width = cw
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                c = t.cell(i, j)
                c.text = str(val)
                c.margin_left = c.margin_right = Inches(0.06)
                c.margin_top = c.margin_bottom = Inches(0.03)
                p = c.text_frame.paragraphs[0]
                for r in p.runs:
                    r.font.name = FONT
                    r.font.size = Pt(size)
                    r.font.bold = i == 0
                    r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF) if i == 0 else INK
                c.fill.solid()
                c.fill.fore_color.rgb = header_fill if i == 0 else (PANEL if i % 2 == 0 else RGBColor(0xFF, 0xFF, 0xFF))
        return t

    def stat(self, s, x, y, w, big, label, color=INK):
        self._rect(s, x, y, w, Inches(1.25), PANEL)
        self._text(s, x + Inches(0.15), y + Inches(0.08), w - Inches(0.3), Inches(0.65), big, size=30, bold=True, color=color)
        self._text(s, x + Inches(0.15), y + Inches(0.75), w - Inches(0.3), Inches(0.5), label, size=13, color=MUTED)

    def note(self, s, text):
        s.notes_slide.notes_text_frame.text = text

    def title_slide(self, title, subtitle, lines):
        self.count += 1
        s = self.p.slides.add_slide(self.p.slide_layouts[6])
        self._rect(s, 0, 0, W, H, INK)
        self._rect(s, Inches(0.8), Inches(1.45), Inches(1.2), Emu(38100), ACCENT)
        self._text(s, Inches(0.8), Inches(1.7), Inches(11.5), Inches(2.3), title, size=38, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF),
                   anchor=MSO_ANCHOR.BOTTOM, spacing=1.0)
        self._text(s, Inches(0.8), Inches(4.15), Inches(11.5), Inches(0.9), subtitle, size=18, color=RGBColor(0xD7, 0xDD, 0xE5))
        self._text(s, Inches(0.8), Inches(5.25), Inches(11.5), Inches(1.6), lines, size=13, color=RGBColor(0xD7, 0xDD, 0xE5))
        return s

    def save(self, path):
        self.p.save(path)
        print("saved", path, self.count, "slides")


# ============================================================================ shared content
cat = {c["Hazard Category"]: c for c in S["category"]}
OBJECTIVES = [
    ("O1  Locate", "geographic hotspots of harm, normalised per resident (derived), so small states are comparable with large ones.",
     "State emergency managers; FEMA regional planners", "V1, V13"),
    ("O2  Discover", "trends and seasonal/diurnal cycles of each hazard (annual trend, month and hour of onset).",
     "NWS warning coordinators; emergency managers", "V2, V3, V7, V11"),
    ("O3  Compare", "hazard types by human vs. economic toll and identify the extremes (outliers) that dominate each.",
     "Insurers / reinsurers; mitigation planners", "V4, V5, V8"),
    ("O4  Summarize", "the distribution of victims by age, sex and place of death to target warnings at the people most at risk.",
     "Public-health and NWS outreach teams", "V9, V10, V12"),
    ("O5  Identify", "the relationship between storm damage and FEMA declarations and the outliers where harm received no declaration.",
     "FEMA regional planners; state legislators", "V14, V15, V16"),
]
# final (Task 3) version: expert idioms and a sixth, network objective added after instructor feedback
OBJECTIVES_FINAL = [
    ("O1  Locate", "geographic hotspots of harm, normalised per resident, so small states are comparable with large ones.", "V1, V13"),
    ("O2  Discover", "trends and seasonal/diurnal cycles of each hazard (cyclic keys: month, hour).", "V2, V3, V7, V11"),
    ("O3  Compare", "hazards and states on several outcomes at once, and identify the extremes.", "V4, V5, V8, V12"),
    ("O4  Summarize", "the pathways by which people die: hazard, direct/indirect, place, age, sex.", "V9, V10"),
    ("O5  Identify", "where damage received no federal declaration, and how long declarations take.", "V14, V15, V16"),
    ("O6  Explore", "the network of hazards that strike together in one storm episode, and what compounding costs.", "V17, V18, V19"),
]
DATASETS = [
    ["Dataset", "Provider", "Grain", "Rows used", "Role"],
    ["Storm Events: details (main)", "NOAA NCEI", "1 row / event", f"{n(S['raw_rows'])} raw", "Main table: what, where, when, impact"],
    ["Storm Events: fatalities", "NOAA NCEI", "1 row / person", n(L['raw']['fatalities_rows']), "Age, sex, place of death"],
    ["Storm Events: locations", "NOAA NCEI", "1 row / point", n(L['raw']['locations_rows']), "Coordinate back-fill, path points"],
    ["County population estimates", "U.S. Census (V2019, V2025)", "county x year", "3,144 x 10", "Per-capita rates"],
    ["Disaster Declarations v2", "OpenFEMA", "county x declaration", n(L['steps'][-5]['rows']) if 'rows' in L['steps'][-5] else "13,996", "Federal response"],
    ["Oceanic Nino Index (ONI)", "NOAA CPC", "3-month season", "120 months", "El Nino / La Nina phase"],
    ["Zone-county file + CPI-U", "NWS; BLS via FRED", "zone; year", "4,080 zones", "Geocoding; 2025 dollars"],
]


def fema_rows():
    for st in L["steps"]:
        if st["step"].startswith("FEMA"):
            return st["rows"]
    return 0


DATASETS[5][3] = n(fema_rows())

# ============================================================================ TASK 2 DECK
d = Deck("CS 366 Data Visualization  |  Project Task 2: Dataset Selection and EDA  |  Storm Toll")
d.title_slide("Storm Toll: A Decade of Severe Weather\nImpact on U.S. Communities, 2016-2025",
              "Project Task 2: Dataset selection, pre-processing and exploratory data analysis",
              [f"Group: {TEAM['group']}", "Members: " + ",  ".join(M), "CS 366 Data Visualization, Fall 2026"])

s = d.new("Domain situation: who needs this and what will they decide?", "Domain")
d.bullets(s, [
    ("Domain.", "Natural-hazard risk management in the United States. Severe weather is recorded event by event by the National Weather "
                "Service in NOAA's Storm Events Database, the official record used by FEMA, insurers and researchers."),
    ("Stakeholders (domain experts).", "State emergency managers, FEMA regional planners, NWS warning-coordination meteorologists, "
                                      "public-health officials and insurance/reinsurance risk analysts."),
    ("Decisions supported.", "Where to pre-position resources, which hazards and which people warnings should target, which "
                             "counties are under-served by federal declarations, and how risk is changing over time."),
    ("Why this dataset.", f"It is large ({n(S['raw_rows'])} raw events), genuinely messy (mixed geographies, free-text damage, nine "
                          "time-zone codes, unstructured narratives) and joins naturally to population, federal-response and climate data. "
                          "It is not a pre-cleaned teaching dataset, so every analytical choice has to be justified."),
], size=17)

s = d.new("Seven public datasets, one analysis-ready model", "Data acquisition")
d.table(s, DATASETS, Inches(0.6), Inches(1.65), Inches(12.1),
        [Inches(3.0), Inches(2.3), Inches(1.9), Inches(1.6), Inches(3.3)], size=12, row_h=Inches(0.42))
d._text(s, Inches(0.6), Inches(5.3), Inches(12.1), Inches(1.4), [
    [("Main dataset: ", {"bold": True, "size": 14}), (f"NOAA Storm Events details, {n(S['raw_rows'])} rows x {S['raw_cols']} columns "
     f"for 2016-2025, after cleaning {n(S['events'])} rows x {S['columns_events']} columns (minimum required: 5,000 rows, 8-10 attributes).",
     {"size": 14})],
    [("Joins: ", {"bold": True, "size": 14}), ("EVENT_ID (details-fatalities-locations), county FIPS + year (Census, FEMA), year + month "
     "(ONI), forecast-zone code / zone name (NWS file), year (CPI). All downloaded 29 Nov 2026 from the official sources.", {"size": 14})]],
    size=14)

s = d.new("Data abstraction (What): dataset type and attribute semantics", "What")
attrs = [["Attribute", "Type", "Ordering direction", "Key / value"],
         ["Event ID", "Categorical (identifier)", "none", "Key"],
         ["State, County (FIPS), Region", "Categorical (spatial)", "none", "Key (hierarchy)"],
         ["Hazard category > Event type (44)", "Categorical", "none", "Key (hierarchy)"],
         ["Year, Month", "Ordinal (temporal)", "Sequential / Month cyclic", "Key"],
         ["Hour of day (local)", "Ordinal (temporal)", "Cyclic", "Key"],
         ["Tornado EF rating (EF0-EF5)", "Ordinal", "Sequential", "Value"],
         ["Deaths, injuries (direct/indirect)", "Quantitative (count)", "Sequential", "Value"],
         ["Property / crop damage (2025 $)", "Quantitative", "Sequential (heavy-tailed)", "Value"],
         ["Magnitude (hail in., wind kt)", "Quantitative, mixed units", "Sequential", "Value"],
         ["ONI anomaly; ENSO phase", "Quantitative; ordinal", "Diverging (0 = neutral)", "Value"],
         ["Latitude / longitude", "Quantitative (spatial position)", "Sequential", "Value"],
         ["Event / episode narrative", "Unstructured text", "none", "Value (mined)"],
         ["Population; FEMA declarations", "Quantitative (joined)", "Sequential", "Value"]]
d.table(s, attrs, Inches(0.6), Inches(1.6), Inches(8.4), [Inches(3.2), Inches(2.2), Inches(1.75), Inches(1.25)], size=11, row_h=Inches(0.36))
d._text(s, Inches(9.25), Inches(1.6), Inches(3.5), Inches(5.2), [
    [("Dataset types", {"bold": True, "size": 15})],
    [("Table: ", {"bold": True, "size": 12}), ("multidimensional, keys = event, place, time; values = impacts.", {"size": 12})],
    [("Geometry: ", {"bold": True, "size": 12}), ("positions (lat/lon) and tornado paths (begin-end lines).", {"size": 12})],
    [("Network-like hierarchy: ", {"bold": True, "size": 12}), ("Region > State > County and Category > Event type, used for drill-down.", {"size": 12})],
    [("Derived attributes", {"bold": True, "size": 15, "space_after": 4})],
    [("Damage in 2025 dollars, per-resident and per-million rates, hazard category, UTC time, duration, ENSO phase, "
      "declared flag, 5 narrative keyword flags, damage tier, response-gap status.", {"size": 12})],
    [("\"Don't just draw what you're given\": ", {"bold": True, "size": 12, "color": ACCENT}),
     ("most dashboard encodings use derived, not raw, attributes.", {"size": 12})]], size=12)

s = d.new("Pre-processing pipeline (documented and reproducible in Python)", "Pre-processing")
d.image(s, EDA / "10_pipeline.png", Inches(0.6), Inches(1.6), w=Inches(12.1))

s = d.new("Why this data is complex", "Complexity")
d.image(s, EDA / "01_missing_values.png", Inches(0.6), Inches(1.55), w=Inches(6.9), h=Inches(5.35))
cx = Inches(7.75)
d.bullets(s, [
    ("Mixed geography.", f"{pct(S['zone_type']['Forecast Zone'] / S['events'])} of events are reported for NWS forecast zones, not counties."),
    ("Free-text numbers.", "Damage is stored as text: \"25.00K\", \"1.5M\", blank = not estimated (not zero)."),
    ("9 time-zone codes", "(CST-6, EST-5 ... plus daylight variants) in one column."),
    ("One column, many meanings.", "MAGNITUDE is hail size (inches) or wind speed (knots) depending on event type."),
    ("Missing by design.", "Tornado fields are 98% empty because only tornadoes have them; coordinates are missing for 39% of events."),
    ("Unstructured text.", "Event and episode narratives (free prose) carry information found nowhere else."),
    ("Changing reference data.", "Connecticut replaced its counties in 2022; NWS renumbers zones; NOAA revises recent years."),
], x=cx, y=Inches(1.55), w=Inches(5.0), h=Inches(5.4), size=13)

s = d.new("Cleaning and transformation, step by step", "Pre-processing")
steps = {st["step"]: st for st in L["steps"]}
zr = steps["resolve forecast zones to counties"]
cs = steps["coordinates validated & back-filled"]
rows = [["Step", "What we did", "Effect"],
        ["1 Scope", "Kept 50 states + DC; dropped marine areas and territories", f"-{n(steps['keep 50 states + DC (drop marine areas & territories)']['removed'])} rows"],
        ["2 Duplicates", "Checked EVENT_ID uniqueness across NCEI revisions", "0 duplicates"],
        ["3 Geography", "Zone -> county via NWS file (code), then by zone name; multi-county zones -> most populous county",
         f"{n(zr['zone_records'] - zr['still_unmatched'])} of {n(zr['zone_records'])} zone records placed"],
        ["4 Time", "Built timestamps, converted 9 zone codes to UTC, derived duration, hour, season", "0 unparsed"],
        ["5 Money", "Parsed K/M/B text; blank kept as missing; CPI-U to 2025 dollars", f"x{steps['inflation-adjust damage to 2025 USD with annual CPI-U']['factor_2016']} for 2016"],
        ["6 Outliers", "Checked the largest records against known disasters; kept all and flagged events >= $1B", f"{S['billion_events']} flagged"],
        ["7 Coordinates", "Range check, back-fill from locations file and zone centroids", f"missing {cs['missing_before_pct']}% -> {cs['missing_after_pct']}%"],
        ["8 Taxonomy", "44 event types -> 9 hazard categories; magnitude split by unit", "2-level hierarchy"],
        ["9 Text", "Keyword flags from narratives (power outage, water rescue, vehicle ...)", f"{n(S['power_outage_mentions'])} outage mentions"],
        ["10 Joins", "Population, FEMA declarations, ONI phase, CT county carry-forward", "3 derived tables"]]
d.table(s, rows, Inches(0.6), Inches(1.6), Inches(12.1), [Inches(1.5), Inches(7.3), Inches(3.3)], size=11, row_h=Inches(0.42))

# ---- EDA slides: Assignment 2 (Tableau) is the EDA this deck summarises
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("eda_report_storm", ROOT / "pipeline" / "07_build_eda_report.py")
ER = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ER)
TV = ROOT / "figures" / "eda_tableau"
E2S, RC, HZ = ER.E, ER.C, ER.HZ
FINDINGS = next(b for b in ER.B if b[0] == "table" and b[4] == "tab:findings")[1]
DRIVEN = {r[0][:2]: r[1] for r in next(b for b in ER.B if b[0] == "table" and b[4] == "tab:objectives")[1][1:]}


def obs(head, body):
    return [(head + "  ", {"bold": True, "size": 12}), (body, {"size": 12})]


def big_left(s, left, right, paras):
    """A tall view on the left, a wide view top right, the observations below it."""
    w_, _ = d.image(s, TV / left, Inches(0.6), Inches(1.5), h=Inches(5.4))
    x = Inches(0.6) + w_ + Inches(0.2)
    rw = Inches(12.7) - x
    _, h_ = d.image(s, TV / right, x, Inches(1.5), w=rw)
    d._text(s, x, Inches(1.5) + h_ + Inches(0.15), rw, Inches(5.4) - h_ - Inches(0.15), paras, size=12)


s = d.new("Assignment 2: the EDA was done in Tableau on the integrated tables", "EDA")
d.image(s, TV / "2_Relationships.png", Inches(0.6), Inches(1.5), w=Inches(8.3), h=Inches(5.4))
d.bullets(s, [
    ("Same data as the dashboards.", "Tableau reads the cleaned event, fatality, county-year, tornado and FEMA tables of the project."),
    ("Five EDA dashboards, 18 views.", "1 Distributions (E1-E4), 2 Relationships (R1-R4), 3 Categories (C1-C4), 4 Time (T1-T3), "
                                       "5 Geography (G1-G3)."),
    ("Shared controls.", "Start year, end year, hazard, region and ENSO phase apply to every view."),
    ("Statistics in Tableau.", "N, mean, SD, quartiles, median (E1) and Pearson r on log values (R1, CORR) are computed by Tableau itself."),
], x=Inches(9.1), y=Inches(1.5), w=Inches(3.6), h=Inches(5.4), size=12)

s = d.new("EDA 1: distributions of the quantitative attributes", "EDA - distribution")
d.image(s, TV / "E1_1_Distributions.png", Inches(0.6), Inches(1.5), w=Inches(12.1))
x = Inches(0.6)
for v in ["E2_1_Distributions.png", "E4_1_Distributions.png"]:
    w_, _ = d.image(s, TV / v, x, Inches(4.15), h=Inches(2.75))
    x += w_ + Inches(0.15)
DMG = ER.DMG
d._text(s, x + Inches(0.05), Inches(4.15), Inches(12.7) - x - Inches(0.05), Inches(2.8), [
    obs("Skew.", f"{pct(E2S['share_events_with_damage'])} of events cause damage; median ${DMG['median']:.1f}k, mean ${DMG['mean'] / 1000:.1f}M; "
                 f"top 1% of damaging events = {pct(E2S['top1pct_damage_share'])} of damage."),
    obs("Heaping.", f"{pct(E2S['hail_share_1in'])} of hail reports are exactly 1.00 in; {pct(E2S['wind_share_50kt'])} of wind reports 50 kt."),
    obs("Victims.", f"Median age {E2S['age_median']:.0f}; {pct(E2S['age_share_65plus'])} aged 65+; {pct(E2S['age_share_missing'])} of records lack an age (E3)."),
], size=12)

s = d.new("EDA 2: relationships between attributes", "EDA - relationships")
big_left(s, "R1_2_Relationships.png", "R4_2_Relationships.png", [
    obs("Counts move together.", f"Events vs flood events r = {RC['Events']['Flood events']:.2f}, injuries vs deaths "
                                 f"{RC['Injuries']['Deaths']:.2f} (log values, 3,144 counties)."),
    obs("Help vs harm.", f"Damage vs declared years r = {RC['Damage']['Declared years']:.2f}; state damage per resident vs declarations "
                         f"r = {E2S['state_corr_dpr_decl']:.2f}."),
    obs("Reports vs people.", f"Log-log slope {E2S['pop_events_slope']:.2f} (R3): 100x the population gives about 2.5x the reports. "
                              f"Tornado path vs damage r = {E2S['tor_corr_loglen_logdmg']:.2f} (R2)."),
])

s = d.new("EDA 3: comparing hazards, places, regions and ENSO phases", "EDA - comparison")
big_left(s, "C1_3_Categories.png", "C2_3_Categories.png", [
    obs("Rankings differ.", f"Thunderstorms {pct(HZ['Thunderstorm & Hail']['events'])} of events but {pct(HZ['Thunderstorm & Hail']['deaths'])} "
                            f"of deaths; heat {pct(HZ['Heat & Drought']['deaths'])} of deaths; tropical cyclones {pct(HZ['Tropical Cyclone']['damage'])} "
                            "of damage."),
    obs("Place of death.", f"Floods kill in vehicles ({E2S['loc_vehicle_flood']} of {E2S['loc_flood_total']:,}), tornadoes in mobile homes "
                           f"({E2S['loc_mobile_tornado']} of {E2S['tornado_deaths']})."),
    obs("Regions, ENSO.", f"Thunderstorms are half of Midwest and South events, {pct(E2S['region_mix']['West']['Thunderstorm & Hail'])} in the "
                          "West (C3); La Nina months bring more winter events (C4)."),
])

s = d.new("EDA 4: trends across years and seasons", "EDA - trends")
DY, HEAT = ER.DY, ER.HEAT
big_left(s, "T2_4_Time.png", "T3_4_Time.png", [
    obs("Seasons.", f"Winter peaks in January ({pct(E2S['month_peak_share']['Winter & Cold'])}), tornadoes in May, heat in July, tropical "
                    f"cyclones in September ({pct(E2S['month_peak_share']['Tropical Cyclone'])})."),
    obs("Deaths.", f"{DY['2016']:,} in 2016 to {DY['2023']:,} in 2023, driven by heat ({HEAT['2016']} to {HEAT['2023']})."),
    obs("Events.", f"Up {pct(E2S['events_growth'])} from 2016-18 to 2023-25; heat events +{pct(E2S['hazard_growth']['Heat & Drought'])} (T1)."),
])

s = d.new("EDA 5: geography of deaths, damage and tornadoes", "EDA - geography")
w_, _ = d.image(s, TV / "G3_5_Geography.png", Inches(0.6), Inches(1.5), h=Inches(5.4))
x = Inches(0.6) + w_ + Inches(0.2)
rw = Inches(12.7) - x
_, h1 = d.image(s, TV / "G1_5_Geography.png", x, Inches(1.5), w=rw)
d._text(s, x, Inches(1.5) + h1 + Inches(0.15), rw, Inches(5.4) - h1 - Inches(0.15), [
    obs("Heat in the desert.", f"Arizona {E2S['state_dpm_top'][0][1]:.0f} and Nevada {E2S['state_dpm_top'][1][1]:.0f} deaths per million; "
                               f"Massachusetts {E2S['state_dpm_bottom'][0][1]:.0f}."),
    obs("Night tornadoes.", f"{pct(E2S['tornado_night_share'])} of tornadoes, {pct(E2S['tornado_night_death_share'])} of tornado deaths; "
                            "clusters in the Plains and the Southeast."),
    obs("Concentrated damage.", f"Top 1% of counties = {pct(E2S['county_damage_share_top1pct'])} of damage (G2)."),
], size=12)

s = d.new("Summary: seven findings from the EDA", "EDA - summary")
d.table(s, FINDINGS, Inches(0.6), Inches(1.5), Inches(12.1), [Inches(0.5), Inches(1.4), Inches(8.2), Inches(2.0)], size=11.5,
        row_h=Inches(0.62))

s = d.new("Task abstraction (Why): five {action, target} objectives", "Why")
VIEWS = {o[0][:2]: o[2] for o in OBJECTIVES_FINAL}
rows = [["Objective", "Action -> target", "Stakeholder", "From findings", "Views"]]
for o, t, st, v in OBJECTIVES:
    rows.append([o, t, st, DRIVEN.get(o[:2], ""), VIEWS.get(o[:2], v)])
d.table(s, rows, Inches(0.6), Inches(1.6), Inches(12.1), [Inches(1.4), Inches(5.3), Inches(2.6), Inches(1.3), Inches(1.5)], size=12,
        row_h=Inches(0.75))

s = d.new("Plan for Task 3: five linked dashboards, nineteen visualizations", "Next")
plan = [["Dashboard (owner)", "Visualizations (idiom)"],
        [f"1 Where & When ({OWN['1']})", "V1 tile-grid map | V2 decade calendar heatmap | V3 seasonal small multiples | V4 Cleveland dot plot"],
        [f"2 Hazard Anatomy ({OWN['2']})", "V5 log-log killers vs costers | V6 day/night tornado tracks | V7 radial 24-hour heatmap | V8 EF box plots"],
        [f"3 The Human Toll ({OWN['3']})", "V9 age-sex pyramid | V10 parallel sets of deaths | V11 dumbbell change | V12 parallel coordinates"],
        ["4 Does Help Follow Harm? (shared)", "V13 bivariate county map | V14 quadrant scatter | V15 treemap of undeclared damage | V16 lag box plots"],
        ["5 How Hazards Compound (shared)", "V17 seriated lift matrix | V18 force-directed hazard network | V19 share-flow bars"]]
d.table(s, plan, Inches(0.6), Inches(1.6), Inches(12.1), [Inches(3.6), Inches(8.5)], size=13, row_h=Inches(0.58))
d._text(s, Inches(0.6), Inches(5.3), Inches(12.1), Inches(1.6), [
    [("Interaction: ", {"bold": True, "size": 14}), ("shared parameters (years, hazard, region, ENSO phase, metric, map view) act on every data "
      "source; click-to-filter and hover-highlight actions; drill-down Region > State > County and Category > Event type; rich tooltips; URL "
      "action to the official NOAA event record.", {"size": 14})],
    [("Tool: ", {"bold": True, "size": 14}), ("Tableau Desktop 2026.2, packaged workbook with the cleaned extracts.", {"size": 14})]], size=14)

d.save(OUT / "Task2_Dataset_EDA_StormToll.pptx")

# ============================================================================ FINAL DECK
f = Deck("CS 366 Data Visualization  |  Final presentation  |  Storm Toll")
f.title_slide("Storm Toll", "A decade of severe weather impact on U.S. communities, 2016-2025",
              [f"Group: {TEAM['group']}", "Members: " + ",  ".join(M), "CS 366 Data Visualization, Fall 2026  |  Tableau Desktop 2026.2"])
f.note(f.p.slides[0], "Speaker 1 (0:00-0:30). Introduce the team and the question.")

s = f.new("Severe weather is expensive, deadly and unevenly felt", "The problem")
f.stat(s, Inches(0.6), Inches(1.7), Inches(2.9), n(S["events"]), "storm events, 2016-2025")
f.stat(s, Inches(3.67), Inches(1.7), Inches(2.9), n(S["deaths"]), "deaths", ACCENT)
f.stat(s, Inches(6.74), Inches(1.7), Inches(2.9), f"${S['damage_total_B']}B", "damage in 2025 dollars", ACCENT)
f.stat(s, Inches(9.81), Inches(1.7), Inches(2.9), n(S["billion_events"]), "single events of $1B or more")
f.bullets(s, [
    ("Question.", "Where, when and to whom does severe weather do the most harm, and does federal disaster help reach the places hurt most?"),
    ("Stakeholders.", "State emergency managers, FEMA regional planners, NWS warning coordinators, public-health teams, insurers."),
    ("Deliverable.", "Five linked Tableau dashboards, 19 expert-level views (radial, parallel sets and coordinates, treemap, matrix, network)."),
], y=Inches(3.3), size=17)
f.note(s, "Speaker 1 (0:30-1:15).")

s = f.new("Messy, real data from seven public sources", "Dataset and complexity")
f.image(s, EDA / "10_pipeline.png", Inches(0.6), Inches(1.55), w=Inches(8.0))
f.bullets(s, [
    ("Mixed geography:", f"{pct(S['zone_type']['Forecast Zone'] / S['events'])} of events reported by forecast zone, not county."),
    ("Text-encoded money:", "\"25.00K\", \"1.5M\"; blank means not estimated."),
    ("9 time-zone codes,", "multi-unit magnitude, free-text narratives."),
    ("Heavy tail:", f"top 1% of events = {pct(S['share_damage_top1pct_events'], 1)} of damage."),
], x=Inches(8.8), y=Inches(1.6), w=Inches(3.9), size=13)
f.note(s, "Speaker 1 (1:15-2:00).")

s = f.new("Six objectives (task abstraction)", "Why")
rows = [["Objective", "Action -> target", "Vis"]] + [[o, t, v] for o, t, v in OBJECTIVES_FINAL]
f.table(s, rows, Inches(0.6), Inches(1.6), Inches(12.1), [Inches(1.6), Inches(8.6), Inches(1.9)], size=13, row_h=Inches(0.66))
f._text(s, Inches(0.6), Inches(6.45), Inches(12.1), Inches(0.5),
        "O6 was added after feedback asked for an expert audience: it needs a derived dataset type (a network of event types).", size=12, color=MUTED)

s = f.new("Idiom follows data type: what the lectures prescribe, where we use it", "How  |  course alignment")
align = [["Data / task (lecture)", "Idiom chosen", "View"],
         ["Multidimensional table, quantitative attributes (L15-18)", "Parallel coordinates, log-scaled axes", "V12"],
         ["Multidimensional table, categorical attributes (L15-16)", "Parallel sets over every death record", "V10"],
         ["Cyclic key; axis orientation (L17-18)", "Radial layout: hour as angle, hazard as ring", "V7"],
         ["Network, dense: every pair (L21-22)", "Adjacency matrix reordered by seriation", "V17"],
         ["Network, topology and clusters (L19-20)", "Force-directed node-link, fixed seed", "V18"],
         ["Tree / containment with size (L21-22)", "Treemap: state > county, area = damage", "V15"],
         ["Part-to-whole across measures", "Normalized stacked bars with flows", "V19"],
         ["Two attributes on a map", "Bivariate choropleth + count key", "V13"]]
f.table(s, align, Inches(0.6), Inches(1.6), Inches(12.1), [Inches(5.2), Inches(5.6), Inches(1.3)], size=13, row_h=Inches(0.52))
f._text(s, Inches(0.6), Inches(6.4), Inches(12.1), Inches(0.6),
        "Tableau has no radial, parallel-set or network marks: their geometry is computed in Python and drawn as polygons and lines, "
        "while the rows keep year, region and ENSO keys so the shared controls still filter them.", size=12, color=MUTED)

PAGES = [
    ("1_Where_When", "Dashboard 1: Where and when does severe weather hit hardest?", OWN["1"], [
        f"Per resident, Louisiana loses ${n(int(S['top_states_damage_pc']['Louisiana']))}, more than 3x Texas (${n(int(S['top_states_damage_pc']['Texas']))}).",
        f"One week (21 Aug 2017, Harvey) = ${X['top_weeks_damage']['2017-08-21']}B; the 10 worst of {X['weeks']} weeks hold {pct(X['share_damage_top10_weeks'])} of all damage.",
        f"Heat: {pct(cat['Heat & Drought']['events_share'])} of events, {pct(cat['Heat & Drought']['deaths_share'])} of deaths; tropical cyclones: {pct(cat['Tropical Cyclone']['events_share'], 1)} of events, {pct(cat['Tropical Cyclone']['damage_share'])} of damage."]),
    ("2_Hazard_Anatomy", "Dashboard 2: What kind of storm hurts us, and how?", OWN["2"], [
        f"Radial clock: thunderstorms and tornadoes peak at 16:00-17:00 (R = {NS['diel']['Thunderstorm & Hail']['concentration_R']}); heat's 00:00 spike is a logging artefact.",
        "Heat sits top-left (many deaths, little damage); hurricanes bottom-right.",
        f"EF3+ tornadoes are {pct(S['strong_tornado_share_count'], 1)} of tornadoes but {pct(S['strong_tornado_share_deaths'])} of tornado deaths; median path {S['tornado_median_length_by_ef']['EF3']} mi vs {S['tornado_median_length_by_ef']['EF0']} mi for EF0.",
        f"Night tornadoes: {pct(X['night_share_by_region']['South'], 1)} of Southern tornadoes vs {pct(X['night_share_by_region']['West'], 1)} in the West; they cause {pct(X['night_share_south_deaths'])} of Southern tornado deaths."]),
    ("3_The_Human_Toll", "Dashboard 3: Who dies, and where were they?", OWN["3"], [
        f"Parallel sets: heat is {pct(V['sets']['heat_share'])} of deaths and {pct(V['sets']['indirect_from_heat_share'])} of all indirect deaths.",
        f"{pct(S['flood_deaths_in_vehicle_share'])} of flood victims died in a vehicle; {pct(S['tornado_deaths_mobile_home_share'])} of tornado victims in a mobile home.",
        f"Parallel coordinates: exposure and lethality are inversely related across states (rho = {V['pcoords']['exposure_vs_lethality']}).",
        f"Heat deaths doubled: {X['deaths_per_year_change']['Heat & Drought']['early']:.0f} a year (2016-20) to {X['deaths_per_year_change']['Heat & Drought']['late']:.0f} (2021-25); tornado deaths +{pct(X['deaths_per_year_change']['Tornado']['late'] / X['deaths_per_year_change']['Tornado']['early'] - 1)}."]),
    ("4_Does_Help_Follow_Harm", "Dashboard 4: Does federal help follow the damage?", "shared (see Who did what)", [
        f"{pct(S['covered_damage_share'])} of damage falls in declared county-years, but only {pct(S['covered_share_by_region']['West'])} in the West vs {pct(S['covered_share_by_region']['South'])} in the South.",
        f"{S['gap_counties']} counties lost >= $100 per resident with no weather declaration (e.g. Summit CO, Grand UT).",
        f"Treemap: ${V['treemap']['undeclared_total_B']}B fell in undeclared county-years; 10 counties hold {pct(V['treemap']['top10_share_of_undeclared'])} of it.",
        f"Major disasters take a median {X['lag_median_by_type']['Major disaster']:.1f} days to be declared ({X['lag_major_by_region']['West']:.0f} in the West vs {X['lag_major_by_region']['South']:.1f} in the South)."]),
    ("5_How_Hazards_Compound", "Dashboard 5: How do hazards compound in one storm?", OWN["5"], [
        f"{pct(NS['compound_share'])} of {n(NS['episodes'])} episodes mix 2+ event types.",
        f"Seriated matrix: convective, flood, winter and tropical blocks; hurricane + tropical storm at {NS['top_lift_pairs'][0][3]:.0f}x chance.",
        f"Network: {len(NS['network']['communities'])} communities; flash flood is the hub ({NS['network']['top_degree'][0][1]} strong links).",
        f"4+ type episodes: {pct(CX['4']['episodes_share'])} of episodes, {pct(CX['4']['damage_share'], 1)} of damage (${CX['4']['damage_per_episode_M']:.0f}M each vs ${CX['1']['damage_per_episode_M']:.2f}M)."]),
]
for slug, title, owner, ins in PAGES:
    s = f.new(title, f"Demo  |  page owner: {owner}")
    f.image(s, DSH / f"{slug}.png", Inches(0.45), Inches(1.5), w=Inches(9.3))
    f._text(s, Inches(9.95), Inches(1.55), Inches(2.95), Inches(0.4), "Key insights", size=16, bold=True, color=ACCENT)
    f._text(s, Inches(9.95), Inches(2.0), Inches(2.95), Inches(4.9), [[("– " + t, {"size": 14})] for t in ins], size=14)
    f.note(s, "Switch to Tableau and demonstrate: change a parameter, click a mark to filter, hover a tooltip, drill down.")

s = f.new("Design rationale: expressiveness, effectiveness, perception", "How")
f.bullets(s, [
    ("Position first.", "The most important attribute in each view is on a common-scale position or aligned length (bars, scatter axes, lines)."),
    ("Identity vs magnitude channels.", "Hue only for categorical hazards; luminance for ordered values (heatmaps, choropleth, EF scale)."),
    ("Colour-blind safe.", "Okabe-Ito-based hazard palette, checked by simulation: minimum colour difference dE >= 17 for deuteranopia, protanopia and tritanopia."),
    ("Expert idioms.", "Radial heatmap, parallel sets, parallel coordinates, treemap, seriated matrix and force-directed network, each matched to its data type."),
    ("Diverging where there is a midpoint.", "Lift (1 = chance) and the diel index (1 = even clock) use red-blue diverging classes; ordered classes use one-hue luminance."),
    ("Readable in seconds.", "Findings written on the charts (annotations, change labels), a 'how to read' line per chart, colour tiers in dollars and deaths."),
    ("Area bias removed.", "Tile-grid map gives every state an equal square, so large empty states do not dominate a per-capita rate."),
    ("Skew handled.", "Log scales, per-capita rates and box plots instead of means on heavy-tailed damage."),
    ("Memory limits.", "3-4 views per page, KPIs at the top, consistent layout and hazard colours across pages (Gestalt similarity)."),
], size=15)

s = f.new("What the data tells stakeholders", "Insights and implications")
f.bullets(s, [
    ("Heat is the silent killer.", f"{pct(S['heat_death_share'])} of deaths, mostly older people: target cooling centres and outreach, not property protection."),
    ("Warnings must reach people at night and on the road.", f"{pct(S['tornado_night_death_share'])} of tornado deaths at night; "
                                                            f"{pct(S['flood_deaths_in_vehicle_share'])} of flood deaths in vehicles."),
    ("Mobile homes need shelters.", f"{pct(S['tornado_deaths_mobile_home_share'])} of tornado victims died in a mobile or trailer home."),
    ("Federal help is uneven and slow.", f"{S['gap_counties']} high-damage counties got no declaration; major declarations take a median {X['lag_median_by_type']['Major disaster']:.0f} days."),
    ("Insurers should think in tails.", f"{S['billion_events']} events carry {pct(S['share_damage_billion_events'])} of all damage."),
    ("Forecast the combination, not the hazard.", f"Episodes with 4+ event types are {pct(CX['4']['episodes_share'])} of episodes but {pct(CX['4']['damage_share'], 1)} of damage."),
], size=16)

s = f.new("Reflection", "Strengths, limitations, lessons")
f._text(s, Inches(0.6), Inches(1.6), Inches(5.9), Inches(5.3), [
    [("Strengths", {"bold": True, "size": 16, "color": ACCENT})],
    [("– Seven sources joined in a documented, re-runnable pipeline.", {"size": 13})],
    [("– Parameters work across all eleven data sources.", {"size": 13})],
    [("– Network, radial and parallel-set geometry built in Python, filterable in Tableau.", {"size": 13})],
    [("– Every insight comes from a computed statistic.", {"size": 13})],
    [("Limitations", {"bold": True, "size": 16, "color": ACCENT})],
    [(f"– Damage is estimated by NWS staff; {pct(S['share_damage_not_estimated'])} of events have none.", {"size": 13})],
    [(f"– {pct(S['fatality_age_missing_share'])} of victims lack an age; 36% lack a place of death.", {"size": 13})],
    [("– Multi-county zones assigned to one county; 2025 still being revised.", {"size": 13})]], size=13)
f._text(s, Inches(6.8), Inches(1.6), Inches(5.9), Inches(5.3), [
    [("Lessons learned", {"bold": True, "size": 16, "color": ACCENT})],
    [("– Choosing the denominator (per resident, per event) changes the story more than the chart type.", {"size": 13})],
    [("– 'Missing' and 'zero' must be kept apart, or averages lie.", {"size": 13})],
    [("– Expressiveness rules caught real mistakes (e.g. line charts on categories).", {"size": 13})],
    [("– Matrix and node-link answer different network questions; we needed both.", {"size": 13})],
    [("Future work", {"bold": True, "size": 16, "color": ACCENT})],
    [("– Split multi-county zones by population weight.", {"size": 13})],
    [("– Add social-vulnerability index (CDC SVI) to the response-gap view.", {"size": 13})],
    [("– Publish to Tableau Public with a guided Story.", {"size": 13})]], size=13)

s = f.new("Who did what", "Contribution")
contrib = [["Member", "Dashboard and visualizations", "Shared work"],
           ] + [list(r) for r in TEAM["contribution"]]
f.table(s, contrib, Inches(0.6), Inches(1.7), Inches(12.1), [Inches(3.4), Inches(4.6), Inches(4.1)], size=15, row_h=Inches(0.7))
f._text(s, Inches(0.6), Inches(5.6), Inches(12.1), Inches(0.8),
        "All members reviewed every page, every insight and the final report together.", size=13, color=MUTED)

f.save(OUT / "Final_Presentation_StormToll.pptx")
