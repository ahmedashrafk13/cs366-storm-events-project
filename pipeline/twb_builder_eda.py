"""
Minimal Tableau workbook (.twb / .twbx) builder.

Writes the same XML structure Tableau Desktop 2026.2 saves, so the generated workbook opens as a
normal, fully editable Tableau workbook (every sheet, calc, parameter, action can be changed in the UI).
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape


def q(v) -> str:
    """XML attribute value (double-quoted)."""
    return '"' + escape(str(v), {'"': "&quot;", "\n": "&#10;"}) + '"'


# ---------------------------------------------------------------------------
# Fields
# ---------------------------------------------------------------------------
@dataclass
class Col:
    name: str
    datatype: str                       # string | integer | real | date | datetime | boolean
    role: str = "dimension"             # dimension | measure
    type: str = "nominal"               # nominal | ordinal | quantitative
    caption: str | None = None
    formula: str | None = None          # calculated field if set
    fmt: str | None = None              # default-format, e.g. 'n#,##0' 'c"$"#,##0' 'p0.0%'
    semantic: str | None = None         # '[State].[Name]', '[County].[Name]', '[Geographical].[Latitude]'
    table_calc: str | None = None       # ordering-type for table calcs: 'Rows' | 'Columns' | 'Table'
    agg: str | None = None              # default aggregation for measures (Sum, Avg)
    in_csv: bool = True
    hidden: bool = False

    @property
    def ref(self):
        return f"[{self.name}]"

    def xml(self) -> str:
        a = []
        if self.agg:
            a.append(f"aggregation={q(self.agg)}")
        if self.caption:
            a.append(f"caption={q(self.caption)}")
        a.append(f"datatype={q(self.datatype)}")
        if self.fmt:
            a.append(f"default-format={q(self.fmt)}")
        if self.hidden:
            a.append('hidden="true"')
        a.append(f"name={q(self.ref)}")
        a.append(f"role={q(self.role)}")
        if self.semantic:
            a.append(f"semantic-role={q(self.semantic)}")
        a.append(f"type={q(self.type)}")
        head = "<column " + " ".join(a)
        if self.formula is None:
            return head + " />"
        inner = f"<calculation class=\"tableau\" formula={q(self.formula)}>"
        if self.table_calc:
            inner += f"<table-calc ordering-type={q(self.table_calc)} />"
        inner += "</calculation>"
        return head + ">" + inner + "</column>"


@dataclass
class Param:
    pid: str                            # 'Parameter 1'
    caption: str
    datatype: str                       # string | integer | real
    value: object
    members: list | None = None         # list domain
    rng: tuple | None = None            # (min, max, step) range domain
    fmt: str | None = None
    aliases: dict | None = None

    @property
    def ref(self):
        return f"[Parameters].[{self.pid}]"

    def lit(self, v):
        return f'"{v}"' if self.datatype == "string" else str(v)

    def xml(self) -> str:
        dom = "list" if self.members is not None else ("range" if self.rng else "any")
        a = [f"caption={q(self.caption)}", f"datatype={q(self.datatype)}"]
        if self.fmt:
            a.append(f"default-format={q(self.fmt)}")
        a += [f"name={q('[' + self.pid + ']')}", f"param-domain-type={q(dom)}", 'role="measure"',
              f"type={q('nominal' if self.datatype == 'string' else 'quantitative')}", f"value={q(self.lit(self.value))}"]
        s = "<column " + " ".join(a) + ">" + f"<calculation class=\"tableau\" formula={q(self.lit(self.value))} />"
        if self.aliases:
            s += "<aliases>" + "".join(f"<alias key={q(self.lit(k))} value={q(v)} />" for k, v in self.aliases.items()) + "</aliases>"
        if self.members is not None:
            s += "<members>" + "".join(f"<member value={q(self.lit(m))} />" for m in self.members) + "</members>"
        if self.rng:
            mn, mx, st = self.rng
            s += f"<range granularity={q(st)} max={q(mx)} min={q(mn)} />"
        return s + "</column>"


# ---------------------------------------------------------------------------
# Datasource
# ---------------------------------------------------------------------------
class DataSource:
    def __init__(self, name: str, caption: str, csv_name: str, cols: list[Col], hierarchies=None, palettes=None, images=None):
        self.name = name                 # e.g. 'federated.events'
        self.caption = caption
        self.csv = csv_name              # file name inside Data/
        self.cols = {c.name: c for c in cols}
        self.hier = hierarchies or {}    # {'Geography': ['Region','State','County']}
        self.palettes = palettes or []   # list of (instance_name, {value: color})
        self.tbl = csv_name.replace(".", "#")
        self.images = images or []       # background images: dicts {name, file, x, y, left, right, top, bottom}

    def add(self, *cols: Col):
        for c in cols:
            self.cols[c.name] = c

    def csv_cols(self):
        return [c for c in self.cols.values() if c.in_csv]

    def xml(self) -> str:
        cid = "textscan." + self.name.split(".")[-1]
        ccols = self.csv_cols()
        rel_cols = "".join(f"<column datatype={q(c.datatype)} name={q(c.name)} ordinal=\"{i}\" />" for i, c in enumerate(ccols))
        rel = (f"<relation connection={q(cid)} name={q(self.csv)} table={q('[' + self.tbl + ']')} type=\"table\">"
               f"<columns character-set=\"UTF-8\" header=\"yes\" locale=\"en_US\" separator=\",\">{rel_cols}</columns></relation>")
        agg_of = {"string": "Count", "integer": "Sum", "real": "Sum", "date": "Year", "datetime": "Year", "boolean": "Count"}
        md = "".join(
            "<metadata-record class=\"column\">"
            f"<remote-name>{escape(c.name)}</remote-name><remote-type>{c.datatype}</remote-type>"
            f"<local-name>{escape(c.ref)}</local-name><parent-name>[{escape(self.csv)}]</parent-name>"
            f"<remote-alias>{escape(c.name)}</remote-alias><ordinal>{i}</ordinal><local-type>{c.datatype}</local-type>"
            f"<aggregation>{agg_of[c.datatype]}</aggregation><contains-null>true</contains-null></metadata-record>"
            for i, c in enumerate(ccols))
        s = (f"<datasource caption={q(self.caption)} inline=\"true\" name={q(self.name)} version=\"18.1\">"
             "<connection class=\"federated\"><named-connections>"
             f"<named-connection caption={q(self.csv.rsplit('.', 1)[0])} name={q(cid)}>"
             f"<connection class=\"textscan\" directory=\"Data\" filename={q(self.csv)} password=\"\" server=\"\" />"
             "</named-connection></named-connections>" + rel + "<metadata-records>" + md + "</metadata-records></connection>"
             "<aliases enabled=\"yes\" />")
        s += "".join(c.xml() for c in self.cols.values())
        for inst, _m in self.palettes:
            mm = re.match(r"\[(\w+):(.+):(\w\w)\]$", inst)
            if not mm:
                continue
            ty = {"nk": "nominal", "ok": "ordinal", "qk": "quantitative"}[mm.group(3)]
            s += (f"<column-instance column={q('[' + mm.group(2) + ']')} derivation={q(DERIV[mm.group(1)])} "
                  f"name={q(inst)} pivot=\"key\" type={q(ty)} />")
        if self.images:
            s += "<mapped-images>" + "".join(
                f"<mapped-image caption={q(im['name'])} expression={q('Image/' + im['file'])} name={q('[' + im['name'] + ']')}>"
                f"<mapping bottom={q(im['bottom'])} left={q(im['left'])} right={q(im['right'])} top={q(im['top'])} "
                f"x={q('[' + im['x'] + ']')} y={q('[' + im['y'] + ']')} />"
                f"<image-options lock-aspect-ratio={q('false' if im.get('stretch') else 'true')} show-entire-image=\"true\" /></mapped-image>"
                for im in self.images) + "</mapped-images>"
        if self.hier:
            s += "<drill-paths>" + "".join(
                f"<drill-path name={q(n)}>" + "".join(f"<field>[{f}]</field>" for f in fs) + "</drill-path>"
                for n, fs in self.hier.items()) + "</drill-paths>"
        s += "<layout dim-ordering=\"alphabetic\" measure-ordering=\"alphabetic\" show-structure=\"true\" />"
        if self.palettes:
            s += "<style><style-rule element=\"mark\">"
            for inst, mapping in self.palettes:
                s += f"<encoding attr=\"color\" field={q(inst)} type=\"palette\">"
                for v, colr in mapping.items():
                    s += f"<map to={q(colr)}><bucket>{escape(v if not isinstance(v, str) else chr(34) + v + chr(34))}</bucket></map>"
                s += "</encoding>"
            s += "</style-rule></style>"
        oid = self.name.split(".")[-1] + "_OBJ"
        s += (f"<object-graph><objects><object caption={q(self.csv)} id={q(oid)}><properties context=\"\">" + rel +
              "</properties></object></objects></object-graph></datasource>")
        return s


# ---------------------------------------------------------------------------
# Field references used on shelves
# ---------------------------------------------------------------------------
DERIV = {"none": "None", "sum": "Sum", "avg": "Avg", "cnt": "Count", "ctd": "CountD", "usr": "User",
         "min": "Min", "max": "Max", "med": "Median", "attr": "Attribute", "yr": "Year", "mn": "Month",
         "tmn": "Month-Trunc", "tyr": "Year-Trunc", "tdy": "Day-Trunc"}


@dataclass(frozen=True)
class F:
    """A shelf field: datasource + column + derivation + pivot type ('nk','ok','qk')."""
    ds: str
    col: str
    d: str = "none"
    t: str = "nk"

    @property
    def inst(self):
        return f"[{self.d}:{self.col}:{self.t}]"

    @property
    def full(self):
        return f"[{self.ds}].{self.inst}"

    def instance_xml(self):
        ty = {"nk": "nominal", "ok": "ordinal", "qk": "quantitative"}[self.t]
        return (f"<column-instance column={q('[' + self.col + ']')} derivation={q(DERIV[self.d])} "
                f"name={q(self.inst)} pivot=\"key\" type={q(ty)} />")


# special shelf tokens
def gen_lat(ds):
    return f"[{ds}].[Latitude (generated)]"


def gen_lon(ds):
    return f"[{ds}].[Longitude (generated)]"


# ---------------------------------------------------------------------------
# Worksheet
# ---------------------------------------------------------------------------
@dataclass
class Pane:
    mark: str = "Automatic"
    color: F | None = None
    size: F | None = None
    text: list = field(default_factory=list)
    tooltip: list = field(default_factory=list)
    lod: list = field(default_factory=list)
    path: F | None = None
    geometry: bool = False
    shape: F | None = None
    labels: bool = False
    mark_color: str | None = None
    mark_size: float | None = None
    tooltip_runs: list | None = None     # list of (text, F|None, bold)
    label_runs: list | None = None
    pane_id: int | None = None
    y_axis: str | None = None            # for multi-measure panes
    x_axis: str | None = None
    reflines: list = field(default_factory=list)  # list of dict
    opacity: float | None = None
    label_pos: str | None = None
    label_cull: bool = True               # False = show labels even when they overlap other marks
    raw_style: str = ""                   # extra pane-level <style-rule> xml (e.g. box-plot fills)


@dataclass
class Sheet:
    name: str
    ds: DataSource
    rows: str = ""
    cols: str = ""
    panes: list = field(default_factory=list)
    title: str | None = None
    subtitle: str | None = None
    bool_filters: list = field(default_factory=list)      # list of F (boolean calc, keep TRUE)
    cat_filters: list = field(default_factory=list)       # list of (F, [members], exclude?)
    sorts: list = field(default_factory=list)             # (dim F, measure F, 'DESC', shelf)
    params_used: list = field(default_factory=list)
    extra_fields: list = field(default_factory=list)      # additional F to declare
    styles: str = ""                                      # raw <style-rule> xml (worksheet level)
    axis_titles: list = field(default_factory=list)       # (field, scope, title)  title "" hides the axis title
    annotation_fill: str | None = None                    # background of point annotations (None = Tableau default)
    palette_rules: list = field(default_factory=list)     # (F, palette name, 'interpolated'|'palette', mapping, reversed)
    show_title: bool = True
    map_view: bool = False
    hide_axes: list = field(default_factory=list)
    fit: str = "entire-view"
    top_n: tuple | None = None                            # (dim F, measure F, param_ref)
    log_axes: list = field(default_factory=list)          # list of F full names with log scale
    reversed_axes: list = field(default_factory=list)
    header_widths: list = field(default_factory=list)     # (field full name, px)
    hide_headers: list = field(default_factory=list)      # (field full name, 'rows'|'cols')
    no_grid: bool = False
    kpi: F | None = None                                  # KPI tile (Measure Names + Multiple Values)
    measure_values: list = field(default_factory=list)    # F list shown via Measure Values
    fold: list = field(default_factory=list)              # (field full, scope) -> dual (folded, synchronised) axis
    dual_axis: bool = False
    context: bool = False
    annotations: list = field(default_factory=list)       # see annotation_xml()                                 # make the parameter filters context filters (for FIXED LODs)
    kpi_color: str = "#1f2a37"
    axis_ranges: list = field(default_factory=list)        # (field full, scope, min, max) fixed axis range
    measure_filters: list = field(default_factory=list)    # (F, min, max) quantitative filter on a measure / aggregate calc
    no_ctx: list = field(default_factory=list)             # bool filters that stay ordinary (not context) when context=True
    header_font: float | None = None                       # font size of row/column header text
    hide_field_labels: bool = False


def _refs_in_formula(formula: str) -> list[str]:
    return re.findall(r"(?<!\.)\[([^\]]+)\]", formula or "")


def run(text, bold=False, color="#1f2a37", size=9, ff=None):
    a = [f"fontcolor={q(color)}", f"fontsize={q(size)}"]
    if bold:
        a.insert(0, 'bold="true"')
    return f"<run {' '.join(a)}>{escape(text)}</run>"


def run_field(fr: str, bold=True, color="#1f2a37", size=9):
    a = [f"fontcolor={q(color)}", f"fontsize={q(size)}"]
    if bold:
        a.insert(0, 'bold="true"')
    return f"<run {' '.join(a)}><![CDATA[<{fr}>]]></run>"


def sheet_xml(sh: Sheet, all_params: dict) -> str:
    ds = sh.ds
    used: list[F] = []

    def use(f):
        if isinstance(f, F) and f not in used:
            used.append(f)

    # A dimension that sits ONLY on the Tooltip shelf must be ATTR()-aggregated (Tableau rejects a bare dimension there)
    shelf_txt0 = sh.rows + " " + sh.cols
    for p in sh.panes:
        structural = {f for f in [p.color, p.size, p.path, p.shape, *p.text, *p.lod] if f is not None}
        conv = {}
        for f in p.tooltip:
            if f.d == "none" and f not in structural and f.full not in shelf_txt0:
                conv[f] = F(f.ds, f.col, "attr", "nk")
        if conv:
            p.tooltip = [conv.get(f, f) for f in p.tooltip]
            if p.tooltip_runs:
                p.tooltip_runs = [(t, conv.get(f, f) if f is not None else None, b) for t, f, b in p.tooltip_runs]
    for p in sh.panes:
        for f in [p.size, p.path, p.shape, *p.text, *p.tooltip, *p.lod]:
            if isinstance(f, F):
                use(f)
        if isinstance(p.color, F):
            use(p.color)
        if p.tooltip_runs:
            for _, f, _b in p.tooltip_runs:
                use(f)
        for r in p.reflines:
            use(r.get("value"))
    for f in sh.bool_filters:
        use(f)
    for f, *_ in sh.cat_filters:
        use(f)
    for f, *_ in sh.measure_filters:
        use(f)
    for s in sh.sorts:
        use(s[0]); use(s[1])
    for f in sh.extra_fields:
        use(f)
    if sh.kpi:
        use(sh.kpi)
    for f in sh.measure_values:
        use(f)
    if sh.top_n:
        use(sh.top_n[0]); use(sh.top_n[1])
    # shelf fields from rows/cols strings
    shelf_txt = sh.rows + " " + sh.cols
    for m in re.finditer(r"\[" + re.escape(ds.name) + r"\]\.\[([a-z]+):([^\]:]+):([nkoq]k)\]", shelf_txt):
        use(F(ds.name, m.group(2), m.group(1), m.group(3)))

    # base columns needed: every column of used fields + columns referenced inside their formulas (recursive)
    need: list[str] = []
    params_needed: set[str] = set(sh.params_used)

    def need_col(cname):
        if cname in need or cname not in ds.cols:
            return
        need.append(cname)
        c = ds.cols[cname]
        if c.formula:
            for pm in re.findall(r"\[Parameters\]\.\[([^\]]+)\]", c.formula):
                params_needed.add(pm)
            for r in _refs_in_formula(re.sub(r"\[Parameters\]\.\[[^\]]+\]", "", c.formula)):
                need_col(r)

    for f in used:
        need_col(f.col)
    map_cols = ""
    if sh.map_view:
        map_cols = ("<column caption=\"Latitude (generated)\" datatype=\"real\" name=\"[Latitude (generated)]\" role=\"measure\" type=\"quantitative\" />"
                    "<column caption=\"Longitude (generated)\" datatype=\"real\" name=\"[Longitude (generated)]\" role=\"measure\" type=\"quantitative\" />")

    title = ""
    if sh.title:
        runs = ""
        tparts = [t for t in re.split(r"(\{P:[^}]+\})", sh.title + ("\n" if sh.subtitle else "")) if t]
        for part in tparts:
            if part.startswith("{P:"):
                runs += run_field("[Parameters].[" + part[3:-1] + "]", bold=True, color="#1f2a37", size=12)
            else:
                runs += run(part, bold=True, color="#1f2a37", size=12)
        if sh.subtitle:
            for part in re.split(r"(\{P:[^}]+\})", sh.subtitle):
                if part.startswith("{P:"):
                    runs += run_field("[Parameters].[" + part[3:-1] + "]", bold=True, color="#b3262d", size=9)
                elif part:
                    runs += run(part, color="#5f6b7a", size=9)
        title = f"<layout-options><title><formatted-text>{runs}</formatted-text></title></layout-options>"

    s = f"<worksheet name={q(sh.name)}>" + title + "<table><view><datasources>"
    s += f"<datasource caption={q(ds.caption)} name={q(ds.name)} />"
    if params_needed:
        s += "<datasource name=\"Parameters\" />"
    s += "</datasources>"
    if sh.map_view:
        s += "<mapsources><mapsource name=\"Tableau\" /></mapsources>"
    if params_needed:
        s += "<datasource-dependencies datasource=\"Parameters\">" + "".join(
            all_params[p].xml() for p in sorted(params_needed)) + "</datasource-dependencies>"
    s += f"<datasource-dependencies datasource={q(ds.name)}>" + map_cols
    s += "".join(ds.cols[c].xml() for c in need)
    s += "".join(f.instance_xml() for f in used) + "</datasource-dependencies>"

    slices = []
    for f in sh.bool_filters:
        ctx = ' context="true"' if (sh.top_n or sh.context) and f not in sh.no_ctx else ""
        s += (f"<filter class=\"categorical\" column={q(f.full)}{ctx}>"
              f"<groupfilter function=\"member\" level={q(f.inst)} member=\"true\" user:ui-domain=\"database\" "
              f"user:ui-enumeration=\"inclusive\" user:ui-marker=\"enumerate\" /></filter>")
        slices.append(f.full)
    for f, members, exclude in sh.cat_filters:
        if len(members) == 1 and not exclude:
            s += (f"<filter class=\"categorical\" column={q(f.full)}><groupfilter function=\"member\" level={q(f.inst)} "
                  f"member={q(chr(34) + members[0] + chr(34))} user:ui-domain=\"database\" user:ui-enumeration=\"inclusive\" "
                  f"user:ui-marker=\"enumerate\" /></filter>")
        else:
            inner = "".join(f"<groupfilter function=\"member\" level={q(f.inst)} member={q(chr(34) + m + chr(34))} />" for m in members)
            if exclude:
                s += (f"<filter class=\"categorical\" column={q(f.full)}><groupfilter function=\"except\" user:ui-domain=\"database\" "
                      f"user:ui-enumeration=\"exclusive\" user:ui-marker=\"enumerate\"><groupfilter function=\"level-members\" level={q(f.inst)} />"
                      f"<groupfilter function=\"union\">{inner}</groupfilter></groupfilter></filter>")
            else:
                s += (f"<filter class=\"categorical\" column={q(f.full)}><groupfilter function=\"union\" user:ui-domain=\"database\" "
                      f"user:ui-enumeration=\"inclusive\" user:ui-marker=\"enumerate\">{inner}</groupfilter></filter>")
        slices.append(f.full)
    for f, mn, mx in sh.measure_filters:
        s += (f"<filter class=\"quantitative\" column={q(f.full)} included-values=\"in-range\">"
              + (f"<min>{mn}</min>" if mn is not None else "") + (f"<max>{mx}</max>" if mx is not None else "") + "</filter>")
        slices.append(f.full)
    if sh.top_n:
        dim, meas, pref = sh.top_n
        s += (f"<filter class=\"categorical\" column={q(dim.full)}><groupfilter count={q(pref)} end=\"top\" function=\"end\" "
              f"units=\"records\" user:ui-marker=\"end\" user:ui-top-by-field=\"true\">"
              f"<groupfilter direction=\"DESC\" expression={q(meas_expr(meas))} function=\"order\" user:ui-marker=\"order\">"
              f"<groupfilter function=\"level-members\" level={q(dim.inst)} user:ui-enumeration=\"all\" /></groupfilter></groupfilter></filter>")
        slices.append(dim.full)
    if sh.measure_values:
        s += (f"<filter class=\"categorical\" column={q('[' + ds.name + '].[:Measure Names]')}><groupfilter function=\"union\" user:op=\"manual\">"
              + "".join(f"<groupfilter function=\"member\" level=\"[:Measure Names]\" member={q(chr(34) + f.full + chr(34))} />" for f in sh.measure_values)
              + "</groupfilter></filter>")
    if sh.kpi:
        s += (f"<filter class=\"categorical\" column={q('[' + ds.name + '].[:Measure Names]')}><groupfilter function=\"union\" user:op=\"manual\">"
              f"<groupfilter function=\"member\" level=\"[:Measure Names]\" member={q(chr(34) + sh.kpi.full + chr(34))} /></groupfilter></filter>")
    if sh.sorts:
        s += "<shelf-sorts>" + "".join(
            f"<shelf-sort-v2 dimension-to-sort={q(d.full)} direction={q(di)} is-on-innermost-dimension=\"true\" "
            f"measure-to-sort-by={q(m.full)} shelf={q(shelf)} />" for d, m, di, shelf in sh.sorts) + "</shelf-sorts>"
    if slices:
        s += "<slices>" + "".join(f"<column>{escape(x)}</column>" for x in slices) + "</slices>"
    s += "<aggregation value=\"true\" /></view>"

    # worksheet-level style
    st = sh.styles
    if sh.palette_rules:
        st += "<style-rule element=\"mark\">"
        for rule in sh.palette_rules:
            f, pal, kind, mapping, rev = rule[:5]
            center = rule[5] if len(rule) > 5 else None
            if kind == "palette" and mapping:
                st += f"<encoding attr=\"color\" field={q(f.full)} type=\"palette\">" + "".join(
                    f"<map to={q(c)}><bucket>{escape(chr(34) + v + chr(34)) if isinstance(v, str) else v}</bucket></map>"
                    for v, c in mapping.items()) + "</encoding>"
            else:
                extra = (' reverse="true"' if rev else "") + (f' center={q(center)}' if center is not None else "")
                st += f"<encoding attr=\"color\" field={q(f.full)} palette={q(pal)}{extra} type=\"interpolated\" />"
        st += "</style-rule>"
    if sh.hide_axes or sh.log_axes or sh.reversed_axes or sh.fold or sh.axis_ranges or sh.axis_titles:
        st += "<style-rule element=\"axis\">"
        rng = {fld: (mn, mx) for fld, _sc, mn, mx in sh.axis_ranges}
        folded = {fld for fld, _sc in sh.fold}
        revset = {fld for fld, _sc in sh.reversed_axes}
        for fld, scope, mn, mx in sh.axis_ranges:
            if fld not in folded:
                rv = ' reverse="true"' if fld in revset else ""
                st += (f"<encoding attr=\"space\" class=\"0\" field={q(fld)} field-type=\"quantitative\" max={q(mx)} min={q(mn)} "
                       f"range-type=\"fixed\"{rv} scope={q(scope)} type=\"space\" />")
        for fld, scope in sh.fold:
            r = (f" max={q(rng[fld][1])} min={q(rng[fld][0])} range-type=\"fixed\"" if fld in rng else "")
            st += (f"<encoding attr=\"space\" class=\"0\" field={q(fld)} field-type=\"quantitative\" fold=\"true\"{r} "
                   f"scope={q(scope)} synchronized=\"true\" type=\"space\" />")
        for fld, scope in [r for r in sh.reversed_axes if r[0] not in rng]:
            st += (f"<encoding attr=\"space\" class=\"0\" field={q(fld)} field-type=\"quantitative\" "
                   f"reverse=\"true\" scope={q(scope)} type=\"space\" />")
        for fld, scope in sh.log_axes:
            st += (f"<encoding attr=\"space\" class=\"0\" field={q(fld)} field-type=\"quantitative\" "
                   f"scale=\"log\" scope={q(scope)} type=\"space\" />")
        for a, scope in sh.hide_axes:
            st += f"<format attr=\"display\" class=\"0\" field={q(a)} scope={q(scope)} value=\"false\" />"
        for a, scope, t in sh.axis_titles:
            st += f"<format attr=\"title\" class=\"0\" field={q(a)} scope={q(scope)} value={q(t)} />"
        st += "</style-rule>"
    if sh.annotation_fill:
        st += (f"<style-rule element=\"annotation\"><format attr=\"fill-color\" value={q(sh.annotation_fill)} />"
               "<format attr=\"line-visibility\" value=\"off\" /></style-rule>")
    if sh.hide_headers:
        st += "<style-rule element=\"header\">" + "".join(
            f"<format attr=\"display\" field={q(f)} scope={q(sc)} value=\"false\" />"
            + (f"<format attr=\"width\" field={q(f)} value=\"0\" />" if sc == "rows" else f"<format attr=\"height\" field={q(f)} value=\"0\" />")
            for f, sc in sh.hide_headers) + "</style-rule>"
        st += ("<style-rule element=\"worksheet\"><format attr=\"display-field-labels\" scope=\"rows\" value=\"false\" />"
               "<format attr=\"display-field-labels\" scope=\"cols\" value=\"false\" /></style-rule>")
    if sh.header_widths or sh.header_font:
        st += "<style-rule element=\"header\">" + "".join(
            f"<format attr=\"width\" field={q(f)} value={q(w)} />" for f, w in sh.header_widths)
        if sh.header_font:
            st += f"<format attr=\"font-size\" value={q(sh.header_font)} />"
        st += "</style-rule>"
    if sh.hide_field_labels and not sh.hide_headers:
        st += ("<style-rule element=\"worksheet\"><format attr=\"display-field-labels\" scope=\"rows\" value=\"false\" />"
               "<format attr=\"display-field-labels\" scope=\"cols\" value=\"false\" /></style-rule>")
    if sh.no_grid:
        st += ("<style-rule element=\"gridline\"><format attr=\"line-visibility\" value=\"off\" /></style-rule>"
               "<style-rule element=\"zeroline\"><format attr=\"line-visibility\" value=\"off\" /></style-rule>")
    if sh.kpi:
        st += (f"<style-rule element=\"cell\"><format attr=\"font-size\" value=\"20\" /><format attr=\"font-weight\" value=\"bold\" />"
               f"<format attr=\"color\" value={q(sh.kpi_color)} /><format attr=\"text-align\" value=\"center\" /></style-rule>"
               "<style-rule element=\"header\"><format attr=\"font-size\" value=\"9\" /><format attr=\"color\" value=\"#5f6b7a\" />"
               "<format attr=\"text-align\" value=\"center\" /></style-rule>")
        sh.panes = [Pane(mark="Text")]
    if sh.map_view:
        st += ("<style-rule element=\"map\"><format attr=\"washout\" value=\"0.0\" /></style-rule>")
    s += f"<style>{st}</style><panes>"
    for i, p in enumerate(sh.panes):
        pid = f" id={q(p.pane_id)}" if p.pane_id is not None else ""
        yax = (f" x-axis-name={q(p.x_axis)}" if p.x_axis else "") + (f" y-axis-name={q(p.y_axis)}" if p.y_axis else "")
        s += f"<pane{pid} selection-relaxation-option=\"selection-relaxation-allow\"{yax}><view><breakdown value=\"auto\" /></view>"
        s += f"<mark class={q(p.mark)} /><encodings>"
        if sh.kpi:
            s += f"<text column={q('[' + ds.name + '].[Multiple Values]')} />"
        if p.color:
            s += f"<color column={q(p.color if isinstance(p.color, str) else p.color.full)} />"
        if p.size:
            s += f"<size column={q(p.size.full)} />"
        if p.shape:
            s += f"<shape column={q(p.shape.full)} />"
        for f in p.text:
            s += f"<text column={q(f if isinstance(f, str) else f.full)} />"
        for f in p.tooltip:
            s += f"<tooltip column={q(f.full)} />"
        for f in p.lod:
            s += f"<lod column={q(f.full)} />"
        if p.path:
            s += f"<path column={q(p.path.full)} />"
        if p.geometry:
            s += f"<geometry column={q('[' + ds.name + '].[Geometry (generated)]')} />"
        s += "</encodings>"
        for k, r in enumerate(p.reflines):
            lab = r.get("label")
            bx = (' boxplot-mark-exclusion="false" boxplot-whisker-type="standard"' if r.get("boxplot") else "")
            prob = ' probability="95"' if r.get("boxplot") else ""
            sym = ' symmetric="false"' if r.get("boxplot") else ""
            s += (f"<reference-line axis-column={q(r['axis'])}{bx} enable-instant-analytics=\"true\" formula={q(r.get('formula', 'average'))} "
                  f"id=\"refline{k}\" label={q(lab or '')} label-type={q('custom' if lab else 'none')}{prob} scope={q(r.get('scope', 'per-table'))}{sym} "
                  f"value-column={q(r['value'].full if isinstance(r['value'], F) else r['value'])} z-order={q(k + 1)} />")
        if p.tooltip_runs:
            body = ""
            for txt, f, b in p.tooltip_runs:
                if f is None:
                    body += run(txt, bold=b, color="#1f2a37" if b else "#5f6b7a", size=11 if b else 9)
                else:
                    if txt:
                        body += run(txt, color="#5f6b7a", size=9)
                    body += run_field(f.full, bold=True, size=9 if not b else 11)
            s += f"<customized-tooltip><formatted-text>{body}</formatted-text></customized-tooltip>"
        if p.label_runs:
            body = ""
            for item in p.label_runs:
                txt, f, b = item[:3]
                sz = item[3] if len(item) > 3 else 9
                colr = item[4] if len(item) > 4 else "#1f2a37"
                body += run(txt, bold=b, color=colr, size=sz) if f is None else run_field(f.full, bold=b, color=colr, size=sz)
            s += f"<customized-label><formatted-text>{body}</formatted-text></customized-label>"
        ms = ""
        if p.labels:
            ms += ("<format attr=\"mark-labels-show\" value=\"true\" /><format attr=\"mark-labels-cull\" value="
                   + ("\"true\"" if p.label_cull else "\"false\"") + " />")
        if p.labels and p.label_pos == "center":
            ms += "<format attr=\"text-align\" value=\"center\" /><format attr=\"vertical-align\" value=\"center\" />"
        elif p.labels and p.label_pos in ("left", "right"):
            ms += f"<format attr=\"text-align\" value={q(p.label_pos)} /><format attr=\"vertical-align\" value=\"center\" />"
        if p.mark_color:
            ms += f"<format attr=\"mark-color\" value={q(p.mark_color)} />"
        if p.mark_size is not None:
            ms += f"<format attr=\"size\" value={q(p.mark_size)} />"
        if p.opacity is not None:
            ms += f"<format attr=\"mark-transparency\" value={q(int(p.opacity * 255))} />"
        if ms or p.raw_style:
            s += "<style>" + (f"<style-rule element=\"mark\">{ms}</style-rule>" if ms else "") + p.raw_style + "</style>"
        s += "</pane>"
    cols = f"[{ds.name}].[:Measure Names]" if sh.kpi else sh.cols
    s += f"</panes><rows>{escape(sh.rows)}</rows><cols>{escape(cols)}</cols>"
    if sh.annotations:
        s += "<annotations>" + "".join(annotation_xml(i, a) for i, a in enumerate(sh.annotations)) + "</annotations>"
    s += "</table></worksheet>"
    return s


def annotation_xml(i, a):
    """Point annotation pinned to axis coordinates (a['x_axis'], a['x']) / (a['y_axis'], a['y']),
    or mark annotation (a['kind'] == 'mark') identified by a tuple of field values."""
    body = "".join(run(t, bold=b, color=c, size=sz) for t, b, c, sz in a["runs"])
    head = (f"<annotation class=\"point\" id={q(i)} mark-position=\"1\" pullback={q(a.get('pullback', 0))} "
            f"text-width={q(a.get('width', 170))}><formatted-text>{body}</formatted-text><point>")
    if a.get("kind") == "mark":
        xf = "".join(f"<field>{escape(f)}</field>" for f in a.get("x_fields", []))
        yf = "".join(f"<field>{escape(f)}</field>" for f in a.get("y_fields", []))
        colsx = "".join(f"<field>{escape(f)}</field>" for f in a["columns"])
        vals = "".join(f"<value>{escape(v)}</value>" for v in a["values"])
        pt = (f"<visual-coordinate class=\"mark\"><tuple-reference><tuple-descriptor><pane-descriptor><x-fields>{xf}</x-fields>"
              f"<y-fields>{yf}</y-fields></pane-descriptor><columns>{colsx}</columns></tuple-descriptor>"
              f"<tuple>{vals}</tuple></tuple-reference></visual-coordinate>")
    else:
        pt = (f"<visual-coordinate class=\"axis\"><x-coord axis-value={q(a['x'])}><node-reference><axis>{escape(a['x_axis'])}</axis>"
              f"</node-reference></x-coord><y-coord axis-value={q(a['y'])}><node-reference><axis>{escape(a['y_axis'])}</axis>"
              f"</node-reference></y-coord><page-reference /></visual-coordinate>")
    return head + pt + f"</point><body x={q(a.get('dx', 60))} y={q(a.get('dy', -30))} /></annotation>"


def meas_expr(f: F) -> str:
    if f.d == "usr":
        return f"[{f.col}]"
    return f"{DERIV[f.d].upper()}([{f.col}])"


# ---------------------------------------------------------------------------
# Dashboards
# ---------------------------------------------------------------------------
CARD = ("<zone-style><format attr=\"border-color\" value=\"#e3e6ea\" /><format attr=\"border-style\" value=\"solid\" />"
        "<format attr=\"border-width\" value=\"1\" /><format attr=\"margin\" value=\"4\" /><format attr=\"padding\" value=\"6\" />"
        "<format attr=\"background-color\" value=\"#ffffff\" /></zone-style>")


class Dash:
    def __init__(self, name, w=1600, h=860, bg="#f4f5f7"):
        self.name, self.w, self.h, self.bg = name, w, h, bg
        self.zones: list[str] = []
        self.sheets: list[str] = []
        self.params: set[str] = set()
        self._id = 100
        self.layout: list = []

    def nid(self):
        self._id += 1
        return self._id

    @staticmethod
    def u(v):  # pixels -> 100000 units
        return v

    def _xy(self, x, y, w, h):
        return (f"h={q(int(h * 100000 / self.h))} w={q(int(w * 100000 / self.w))} "
                f"x={q(int(x * 100000 / self.w))} y={q(int(y * 100000 / self.h))}")

    def sheet(self, name, x, y, w, h, show_title=True):
        self.sheets.append(name)
        self.layout.append((name, x, y, w, h))
        st = "" if show_title else ' show-title="false"'
        self.zones.append(f"<zone {self._xy(x, y, w, h)} id={q(self.nid())} name={q(name)}{st}>{CARD}</zone>")

    def text(self, runs_xml, x, y, w, h, bg="#ffffff", border=False, pad=8):
        zs = (f"<zone-style><format attr=\"border-style\" value=\"{'solid' if border else 'none'}\" />"
              f"<format attr=\"border-color\" value=\"#e3e6ea\" /><format attr=\"margin\" value=\"4\" />"
              f"<format attr=\"padding\" value=\"{pad}\" /><format attr=\"background-color\" value={q(bg)} /></zone-style>")
        self.zones.append(f"<zone {self._xy(x, y, w, h)} id={q(self.nid())} type-v2=\"text\"><formatted-text>{runs_xml}</formatted-text>{zs}</zone>")

    def param(self, pid, x, y, w, h, mode="compact"):
        self.params.add(pid)
        self.zones.append(f"<zone {self._xy(x, y, w, h)} id={q(self.nid())} mode={q(mode)} param={q('[Parameters].[' + pid + ']')} type-v2=\"paramctrl\">"
                          "<zone-style><format attr=\"margin\" value=\"4\" /><format attr=\"padding\" value=\"2\" /></zone-style></zone>")

    def legend(self, sheet_name, field_full, x, y, w, h, kind="color"):
        self.zones.append(f"<zone {self._xy(x, y, w, h)} id={q(self.nid())} name={q(sheet_name)} param={q(field_full)} type-v2={q(kind)}>"
                          "<zone-style><format attr=\"margin\" value=\"4\" /></zone-style></zone>")

    def nav(self, target, label, x, y, w, h, active=False):
        bg = "#1f2a37" if active else "#ffffff"
        fg = "#ffffff" if active else "#1f2a37"
        self.zones.append(
            f"<zone {self._xy(x, y, w, h)} id={q(self.nid())} type-v2=\"dashboard-object\" is-fixed=\"true\">"
            f"<button action={q('tabdoc:goto-sheet window-id=' + chr(34) + target + chr(34))} button-type=\"text\">"
            f"<button-visual-state><caption>{escape(label)}</caption><format attr=\"font-color\" value={q(fg)} />"
            f"<format attr=\"font-size\" value=\"10\" /></button-visual-state></button>"
            f"<zone-style><format attr=\"background-color\" value={q(bg)} /><format attr=\"border-color\" value=\"#1f2a37\" />"
            f"<format attr=\"border-style\" value=\"solid\" /><format attr=\"border-width\" value=\"1\" /><format attr=\"margin\" value=\"3\" /></zone-style></zone>")

    def xml(self, all_params) -> str:
        s = f"<dashboard name={q(self.name)}><style /><size maxheight={q(self.h)} maxwidth={q(self.w)} minheight={q(self.h)} minwidth={q(self.w)} />"
        if self.params:
            s += "<datasources><datasource name=\"Parameters\" /></datasources><datasource-dependencies datasource=\"Parameters\">"
            s += "".join(all_params[p].xml() for p in sorted(self.params)) + "</datasource-dependencies>"
        s += (f"<zones><zone h=\"100000\" id=\"1\" type-v2=\"layout-basic\" w=\"100000\" x=\"0\" y=\"0\">" + "".join(self.zones) +
              f"<zone-style><format attr=\"background-color\" value={q(self.bg)} /></zone-style></zone></zones></dashboard>")
        return s


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
def filter_action(name, caption, dash, src_sheet, exclude=None, fields=None, hover=False, target=None):
    ex = f"<param name=\"exclude\" value={q(exclude)} />" if exclude else ""
    fl = (f"<param name=\"field-captions\" value={q(','.join(fields))} />" if fields else
          "<param name=\"special-fields\" value=\"all\" />")
    return (f"<action caption={q(caption)} name={q('[' + name + ']')}><activation auto-clear=\"true\" type={q('on-hover' if hover else 'on-select')} />"
            f"<source dashboard={q(dash)} type=\"sheet\" worksheet={q(src_sheet)} />"
            f"<command command=\"tsc:tsl-filter\">{ex}{fl}<param name=\"target\" value={q(target or dash)} /></command></action>")


def highlight_action(name, caption, dash, src_sheet, fields):
    return (f"<action caption={q(caption)} name={q('[' + name + ']')}><activation auto-clear=\"true\" type=\"on-hover\" />"
            f"<source dashboard={q(dash)} type=\"sheet\" worksheet={q(src_sheet)} />"
            f"<command command=\"tsc:brush\"><param name=\"field-captions\" value={q(','.join(fields))} />"
            f"<param name=\"target\" value={q(dash)} /></command></action>")


def param_action(name, caption, dash, src_sheet, source_field_full, param_pid):
    """Parameter action: selecting a mark sets a parameter to that mark's value of source_field_full."""
    return (f"<edit-parameter-action caption={q(caption)} name={q('[' + name + ']')}><activation type=\"on-select\" />"
            f"<source dashboard={q(dash)} type=\"sheet\" worksheet={q(src_sheet)} /><agg-type type=\"attr\" />"
            f"<params><param name=\"source-field\" value={q(source_field_full)} />"
            f"<param name=\"target-parameter\" value={q('[Parameters].[' + param_pid + ']')} /></params></edit-parameter-action>")


def url_action(name, caption, dash, src_sheet, url):
    return (f"<action caption={q(caption)} name={q('[' + name + ']')}><activation type=\"on-select\" />"
            f"<source dashboard={q(dash)} type=\"sheet\" worksheet={q(src_sheet)} />"
            f"<link caption={q(caption)} delimiter=\",\" escape=\"\\\" expression={q(url)} multi-select=\"false\" url-escape=\"true\" /></action>")


# ---------------------------------------------------------------------------
# Workbook
# ---------------------------------------------------------------------------
def window_xml(sheet_names, dashboards, active):
    s = "<windows source-height=\"37\">"
    for n in sheet_names:
        mx = ' maximized="true"' if n == active else ""
        s += (f"<window class=\"worksheet\"{mx} name={q(n)}><cards><edge name=\"left\"><strip size=\"160\"><card type=\"pages\" />"
              "<card type=\"filters\" /><card type=\"marks\" /></strip></edge><edge name=\"top\"><strip size=\"2147483647\">"
              "<card type=\"columns\" /></strip><strip size=\"2147483647\"><card type=\"rows\" /></strip><strip size=\"2147483647\">"
              "<card type=\"title\" /></strip></edge></cards><viewpoint><zoom type=\"entire-view\" /></viewpoint></window>")
    for d in dashboards:
        mx = ' maximized="true"' if d.name == active else ""
        s += f"<window class=\"dashboard\"{mx} name={q(d.name)}><viewpoints>" + "".join(
            f"<viewpoint name={q(n)}><zoom type=\"entire-view\" /></viewpoint>" for n in d.sheets) + "</viewpoints><active id=\"-1\" /></window>"
    return s + "</windows>"


CUSTOM_PALETTES: dict = {}   # name -> (type, [colours]); written into <preferences> so encodings can use them by name


def workbook_xml(datasources, params, sheets, dashboards, actions, active, use_map=False):
    pd_xml = "".join(p.xml() for p in params.values())
    s = ("<?xml version='1.0' encoding='utf-8' ?>\n"
         "<workbook xmlns:user=\"http://www.tableausoftware.com/xml/user\" locale=\"en_US\" original-version=\"18.1\" source-build=\"2026.2.2 (20262.26.0819.2015)\" "
         "source-platform=\"win\" version=\"18.1\"><document-format-change-manifest><AnimationOnByDefault /><IntuitiveSorting />"
         "<IntuitiveSorting_SP2 /><MarkAnimation /><ObjectModelEncapsulateLegacy /><ParameterAction /><ParameterActionClearSelection /><ObjectModelTableType /><SchemaViewerObjectModel />"
         "<SetMembershipControl /></document-format-change-manifest><preferences><preference name=\"ui.encoding.shelf.height\" value=\"24\" />"
         "<preference name=\"ui.shelf.height\" value=\"26\" />"
         + "".join(f"<color-palette custom=\"true\" name={q(n)} type={q(t)}>" + "".join(f"<color>{c}</color>" for c in cs)
                   + "</color-palette>" for n, (t, cs) in CUSTOM_PALETTES.items())
         + "</preferences>")
    s += "<datasources>"
    if params:
        s += f"<datasource hasconnection=\"false\" inline=\"true\" name=\"Parameters\" version=\"18.1\"><aliases enabled=\"yes\" />{pd_xml}</datasource>"
    s += "".join(d.xml() for d in datasources) + "</datasources>"
    if use_map:
        s += "<mapsources><mapsource name=\"Tableau\" /></mapsources>"
    if actions:
        ordered = [a for a in actions if not a.startswith("<edit-parameter-action")] +                   [a for a in actions if a.startswith("<edit-parameter-action")]
        s += "<actions>" + "".join(ordered) + "</actions>"
    s += "<worksheets>" + "".join(sheet_xml(sh, params) for sh in sheets) + "</worksheets>"
    if dashboards:
        s += "<dashboards>" + "".join(d.xml(params) for d in dashboards) + "</dashboards>"
    s += window_xml([sh.name for sh in sheets], dashboards, active)
    s += "</workbook>"
    return s


def package(twb_xml: str, out_twbx: Path, data_files: dict[str, Path], image_files: dict[str, Path] | None = None):
    name = out_twbx.stem + ".twb"
    with zipfile.ZipFile(out_twbx, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(name, twb_xml)
        for arc, p in data_files.items():
            z.write(p, "Data/" + arc)
        for arc, p in (image_files or {}).items():
            z.write(p, "Image/" + arc)
