"""
Tables for the expert-level views added on 12 Dec 2026 (lectures 15-22: spatial axis orientation, networks and trees).

  hour_clock.csv        V7   radial 24-hour heatmap: one annular-sector polygon per (hazard ring, hour); counts kept by
                             year/region/ENSO so every dashboard control still drives the view (geometry repeated per row)
  state_profiles.csv    V12  parallel coordinates: one row per (state, year, hazard, ENSO, axis) with the raw counts;
                             the per-capita rates and the per-axis log min-max scaling are computed in Tableau
  fatality_sets.csv     V10  parallel sets (hazard -> direct/indirect -> place of death -> age band): ribbon and bar
                             polygons pre-computed for every Hazard x Region control setting (50 layouts)
  hazard_matrix.csv     V17  adjacency matrix of event types that occur in the same NOAA episode (ordered pairs + diagonal)
  hazard_network.csv    V18  force-directed node-link diagram of the same network (fixed-seed layout, edge + node rows)
  episode_shares.csv    V19  share-flow bars: episode complexity (number of distinct event types) vs. share of each impact
  network_stats.json         numbers quoted in the report and slides
"""
import itertools
import json
from collections import Counter
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import leaves_list, linkage, optimal_leaf_ordering
from scipy.spatial.distance import squareform

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
REGIONS = ["Northeast", "Midwest", "South", "West"]
HAZ = ["Tornado", "Thunderstorm & Hail", "Flooding", "Winter & Cold", "Heat & Drought", "Tropical Cyclone",
       "Non-Convective Wind", "Wildfire & Smoke", "Coastal, Surf & Fog"]
stats = {}

ev = pd.read_csv(CLEAN / "storm_events.csv", low_memory=False,
                 usecols=["Event ID", "Episode ID", "Begin UTC", "Year", "Region", "State", "State Abbr", "Hazard Category",
                          "Event Type", "Hour (local)", "Deaths", "Injuries", "Total Damage", "ENSO Phase",
                          "State Population (avg)"])
KEYS = ["Year", "Region", "ENSO Phase"]

# ---------------------------------------------------------------------------
# V7  radial hour-of-day clock
# ---------------------------------------------------------------------------
hc = ev.groupby(["Hazard Category", "Hour (local)"] + KEYS).agg(Events=("Event ID", "size"), Deaths=("Deaths", "sum")).reset_index()
# ring order: by circular mean hour of each hazard's events (inner ring = earliest peak), so the phase shift reads outward
tot = ev.groupby(["Hazard Category", "Hour (local)"]).size().unstack(fill_value=0)
ang = 2 * np.pi * np.arange(24) / 24
cm = {}
for h in tot.index:
    w = tot.loc[h].values
    cm[h] = (np.degrees(np.arctan2((w * np.sin(ang)).sum(), (w * np.cos(ang)).sum())) % 360) / 15
    stats.setdefault("diel", {})[h] = {"circular_mean_hour": round(float(cm[h]), 1),
                                       "concentration_R": round(float(np.hypot((w * np.sin(ang)).sum(), (w * np.cos(ang)).sum()) / w.sum()), 3),
                                       "peak_hour": int(np.argmax(w)), "peak_to_trough": round(float(w.max() / max(w.min(), 1)), 1)}
rings = sorted(HAZ, key=lambda h: cm[h])
R0, RW = 0.28, (1 - 0.28) / len(rings)
SEAM = np.radians(7)                       # small gap at midnight that carries the ring numbers


def theta(h):                              # clockwise from 12 o'clock, midnight at the top
    return SEAM / 2 + (2 * np.pi - SEAM) * h / 24


geo = []
for ri, h in enumerate(rings):
    r_in, r_out = R0 + ri * RW + 0.004, R0 + (ri + 1) * RW - 0.004
    for hr in range(24):
        arc = np.linspace(theta(hr + 0.03), theta(hr + 0.97), 4)
        pts = [(r_out * np.sin(a), r_out * np.cos(a)) for a in arc] + [(r_in * np.sin(a), r_in * np.cos(a)) for a in arc[::-1]]
        for v, (x, y) in enumerate(pts):
            geo.append((h, hr, ri + 1, v + 1, round(x, 5), round(y, 5)))
geo = pd.DataFrame(geo, columns=["Hazard Category", "Hour (local)", "Ring", "Vertex", "X", "Y"])
clock = hc.merge(geo, on=["Hazard Category", "Hour (local)"])
clock["Kind"] = "cell"
clock["Hour Label"] = clock["Hour (local)"].map(lambda h: f"{h:02d}:00-{h:02d}:59")
labs = []
for ri, h in enumerate(rings):
    rm = R0 + (ri + 0.5) * RW
    labs.append({"Kind": "ring number", "Label ID": f"n{ri + 1}", "Label": str(ri + 1), "X": 0.0, "Y": round(rm, 4)})
    col, row = divmod(ri, 3)
    labs.append({"Kind": "ring name", "Label ID": f"k{ri + 1}", "Label": f"{ri + 1}  {h}", "X": [-0.92, 0.0, 0.92][col],
                 "Y": round(-1.36 - row * 0.15, 4)})
for hr, txt in [(0, "midnight"), (3, "03"), (6, "06"), (9, "09"), (12, "noon"), (15, "15"), (18, "18"), (21, "21")]:
    a = theta(hr)
    labs.append({"Kind": "hour", "Label ID": f"h{hr}", "Label": txt, "X": round(1.09 * np.sin(a), 4), "Y": round(1.09 * np.cos(a), 4)})
labs.append({"Kind": "ring name", "Label ID": "k0", "Label": "Rings, numbered from the centre outward:", "X": 0.0, "Y": -1.22})
clock = pd.concat([clock, pd.DataFrame(labs)], ignore_index=True)
for c in ["Hour (local)", "Year", "Events", "Deaths", "Ring", "Vertex"]:
    clock[c] = clock[c].astype("Int64")
clock.to_csv(CLEAN / "hour_clock.csv", index=False)
stats["ring_order_inner_to_outer"] = rings
print("hour_clock", clock.shape)

# ---------------------------------------------------------------------------
# V12  state profiles for parallel coordinates
# ---------------------------------------------------------------------------
sp = ev.groupby(["State", "State Abbr", "Region", "Year", "Hazard Category", "ENSO Phase"]).agg(
    Events=("Event ID", "size"), Deaths=("Deaths", "sum"), Injuries=("Injuries", "sum"), Damage=("Total Damage", "sum"),
    Population=("State Population (avg)", "mean")).reset_index()
AXES = [(1, "Exposure", "events per 100k residents per year"),
        (2, "Economic loss", "damage $ per resident per year"),
        (3, "Loss per event", "damage $k per event"),
        (4, "Lethality", "deaths per 1,000 events"),
        (5, "Mortality", "deaths per million residents per year"),
        (6, "Morbidity", "injuries per million residents per year")]
ax = pd.DataFrame(AXES, columns=["Axis", "Axis Name", "Axis Unit"])
prof = sp.merge(ax, how="cross")
prof.to_csv(CLEAN / "state_profiles.csv", index=False)
print("state_profiles", prof.shape)

# ---------------------------------------------------------------------------
# V10  parallel sets of fatality records
# ---------------------------------------------------------------------------
fa = pd.read_csv(CLEAN / "storm_fatalities.csv")


def age_band(a):
    if pd.isna(a):
        return "Age unknown"
    return "0-17" if a < 18 else "18-44" if a < 45 else "45-64" if a < 65 else "65+"


fa["Age Band"] = fa["Age"].map(age_band)
fa["Death Type"] = fa["Fatality Type"]
fa["Place"] = fa["Location Group"].replace({"Other / unknown": "Other / unknown place"})
HAZ_ORDER = fa["Hazard Category"].value_counts().index.tolist()
ORDERS = {"Hazard Category": HAZ_ORDER, "Death Type": ["Direct", "Indirect"],
          "Place": ["Outdoors", "In a vehicle", "In water / boating", "At home (permanent)", "Mobile / trailer home", "Other / unknown place"],
          "Age Band": ["0-17", "18-44", "45-64", "65+", "Age unknown"]}
DIMS = list(ORDERS)
AX_TITLE = {"Hazard Category": "Hazard", "Death Type": "Direct / indirect", "Place": "Place of death", "Age Band": "Age"}
BARW, NS = 0.035, 14
GAP_AX = {0: 0.022, 1: 0.085, 2: 0.07, 3: 0.022}   # middle axes keep a gap above every category for its label
CHAR_U = 0.036                      # x-units per character of 8 pt text at the dashboard size
sets_rows = []


def sigmoid_pts(x0, x1, n):
    t = np.linspace(0, 1, n)
    s = 1 / (1 + np.exp(-12 * (t - 0.5)))
    s = (s - s[0]) / (s[-1] - s[0])
    return x0 + (x1 - x0) * t, s


for hsel in ["All"] + HAZ:
    for rsel in ["All"] + REGIONS:
        d = fa
        if hsel != "All":
            d = d[d["Hazard Category"] == hsel]
        if rsel != "All":
            d = d[d["Region"] == rsel]
        N = len(d)
        if N == 0:
            continue
        sel = dict(**{"Hazard Sel": hsel, "Region Sel": rsel})
        # category spans on each axis (top-down; y = 1 at the top)
        span, scale_ax = {}, {}
        for k, dim in enumerate(DIMS):
            cats = [c for c in ORDERS[dim] if (d[dim] == c).any()]
            middle = 0 < k < len(DIMS) - 1
            gap = GAP_AX[k]
            scale_ax[k] = (1 - gap * (len(cats) if middle else len(cats) - 1)) / N
            y = 1.0 - (gap if middle else 0)
            for c in cats:
                h = (d[dim] == c).sum() * scale_ax[k]
                span[(k, c)] = [y, y - h, y]          # top, bottom, running cursor (outgoing)
                y -= h + gap
            # bars + label rows
            for c in cats:
                top, bot, _ = span[(k, c)]
                n = int((d[dim] == c).sum())
                pid = f"bar|{k}|{c}"
                for v, (x, yy) in enumerate([(k - BARW / 2, top), (k + BARW / 2, top), (k + BARW / 2, bot), (k - BARW / 2, bot)]):
                    sets_rows.append({**sel, "Kind": "bar", "Shape ID": pid, "Vertex": v + 1, "X": x, "Y": yy, "Colour Key": "Axis bar",
                                      "Axis": AX_TITLE[dim], "From": c, "To": "", "Hazard Category": "", "Deaths": n,
                                      "Share": n / N, "Label": ""})
                lab = f"{c}  {n / N:.0%}" if n / N >= (0.06 if k == 0 else 0.04) else ""
                off = 0.035 + len(lab) * CHAR_U / 2
                lx, ly = (k, top + GAP_AX[k] / 2) if middle else (k + (-off if k == 0 else off), (top + bot) / 2)
                sets_rows.append({**sel, "Kind": "label", "Shape ID": f"lab|{k}|{c}", "Vertex": 1,
                                  "X": round(lx, 4), "Y": round(ly, 5), "Colour Key": "Axis bar",
                                  "Axis": AX_TITLE[dim], "From": c, "To": "", "Hazard Category": "", "Deaths": n, "Share": n / N,
                                  "Label": lab, "Label Side": "left" if k == len(DIMS) - 1 else "right"})
        # incoming cursors
        incur = {key: v[0] for key, v in span.items()}
        for k in range(len(DIMS) - 1):
            a, b = DIMS[k], DIMS[k + 1]
            scale, scale_in = scale_ax[k], scale_ax[k + 1]
            g = d.groupby(["Hazard Category", a, b]).size()
            # outgoing order: within source cat, by hazard order then target order; incoming: within target, by hazard then source
            items = [(hz, ca, cb, n) for (hz, ca, cb), n in g.items()]
            hz_i = {h: i for i, h in enumerate(HAZ_ORDER)}
            out_sorted = sorted(items, key=lambda t: (ORDERS[a].index(t[1]) if a != "Hazard Category" else hz_i[t[1]],
                                                     hz_i[t[0]], ORDERS[b].index(t[2])))
            pos = {}
            for hz, ca, cb, n in out_sorted:
                h = n * scale
                y0 = span[(k, ca)][2]
                span[(k, ca)][2] -= h
                pos[(hz, ca, cb)] = [y0, y0 - h]
            in_sorted = sorted(items, key=lambda t: (ORDERS[b].index(t[2]), hz_i[t[0]], ORDERS[a].index(t[1]) if a != "Hazard Category" else hz_i[t[1]]))
            for hz, ca, cb, n in in_sorted:
                h = n * scale_in
                y0 = incur[(k + 1, cb)]
                incur[(k + 1, cb)] -= h
                pos[(hz, ca, cb)] += [y0, y0 - h]
            for (hz, ca, cb), (lt, lb, rt, rb) in pos.items():
                n = int(g[(hz, ca, cb)])
                xs, s = sigmoid_pts(k + BARW / 2, k + 1 - BARW / 2, NS)
                top = list(zip(xs, lt + (rt - lt) * s))
                bot = list(zip(xs[::-1], (lb + (rb - lb) * s)[::-1]))
                pid = f"rib|{k}|{hz}|{ca}|{cb}"
                for v, (x, yy) in enumerate(top + bot):
                    sets_rows.append({**sel, "Kind": "ribbon", "Shape ID": pid, "Vertex": v + 1, "X": round(x, 4), "Y": round(yy, 5),
                                      "Colour Key": hz, "Axis": f"{AX_TITLE[a]} to {AX_TITLE[b]}", "From": ca, "To": cb,
                                      "Hazard Category": hz, "Deaths": n, "Share": n / N, "Label": ""})
sets = pd.DataFrame(sets_rows)
sets["Label Side"] = sets["Label Side"].fillna("")
# Deaths are repeated on every vertex; tooltips use MIN(). Round floats to keep the file small.
for c in ["X", "Y", "Share"]:
    sets[c] = sets[c].round(5)
sets.to_csv(CLEAN / "fatality_sets.csv", index=False)
stats["sets_axes"] = [AX_TITLE[d] for d in DIMS]
print("fatality_sets", sets.shape)

# ---------------------------------------------------------------------------
# Episodes: which event types share a NOAA episode (one storm system, one forecast office)
# ---------------------------------------------------------------------------
ev = ev.sort_values(["Episode ID", "Begin UTC"])
first = ev.groupby("Episode ID").first()
epi_types = ev.groupby("Episode ID")["Event Type"].agg(lambda s: sorted(set(s)))
type_cat = ev.groupby("Event Type")["Hazard Category"].agg(lambda s: s.mode().iloc[0]).to_dict()
n_eps_type = Counter(t for ts in epi_types for t in ts)
KEEP = sorted([t for t, n in n_eps_type.items() if n >= 50], key=lambda t: -n_eps_type[t])
stats["types_total"], stats["types_kept"] = len(n_eps_type), len(KEEP)
stats["types_dropped"] = sorted(set(n_eps_type) - set(KEEP))
NEP = len(epi_types)

# decade co-occurrence and lift
pairs = Counter()
for ts in epi_types:
    ks = [t for t in ts if t in KEEP]
    for a, b in itertools.combinations(ks, 2):
        pairs[(a, b)] += 1
NEP_ALL = NEP
NEP = sum(1 for ts in epi_types if any(t in KEEP for t in ts))   # lift denominator, identical to V17's Tableau formula
stats["episodes_with_retained_types"] = NEP
idx = {t: i for i, t in enumerate(KEEP)}
L = np.zeros((len(KEEP), len(KEEP)))
for (a, b), n in pairs.items():
    lift = n * NEP / (n_eps_type[a] * n_eps_type[b])
    L[idx[a], idx[b]] = L[idx[b], idx[a]] = np.log2(lift) if n >= 5 else 0
# seriation: average-linkage clustering on the rows of the log2-lift matrix, optimal leaf ordering
feat = np.clip(L, -3, 3)
np.fill_diagonal(feat, 3)
D = np.sqrt(((feat[:, None, :] - feat[None, :, :]) ** 2).sum(-1))
Z = optimal_leaf_ordering(linkage(squareform(D, checks=False), "average"), squareform(D, checks=False))
order = [KEEP[i] for i in leaves_list(Z)]
ORD = {t: i + 1 for i, t in enumerate(order)}
stats["matrix_order"] = order

rows = []
for eid, ts in epi_types.items():
    ks = [t for t in ts if t in KEEP]
    if not ks:
        continue
    f = first.loc[eid]
    base = (int(f["Year"]), f["Region"], f["ENSO Phase"])
    for a in ks:
        rows.append((a, a) + base + (1, 1 / len(ks)))
    for a, b in itertools.permutations(ks, 2):
        rows.append((a, b) + base + (1, 0.0))
mx = pd.DataFrame(rows, columns=["Type A", "Type B", "Year", "Region", "ENSO Phase", "Episodes", "Episode Weight"])
mx = mx.groupby(["Type A", "Type B", "Year", "Region", "ENSO Phase"], as_index=False).sum()
mx["Category A"] = mx["Type A"].map(type_cat)
mx["Category B"] = mx["Type B"].map(type_cat)
mx["Order A"] = mx["Type A"].map(ORD)
mx["Order B"] = mx["Type B"].map(ORD)
mx["Diagonal"] = (mx["Type A"] == mx["Type B"]).astype(int)
mx["Scaffold"] = 0
sc = pd.DataFrame([(a, b) for a in KEEP for b in KEEP], columns=["Type A", "Type B"])
sc["Episodes"], sc["Episode Weight"], sc["Scaffold"] = 0, 0.0, 1
sc["Category A"], sc["Category B"] = sc["Type A"].map(type_cat), sc["Type B"].map(type_cat)
sc["Order A"], sc["Order B"] = sc["Type A"].map(ORD), sc["Type B"].map(ORD)
sc["Diagonal"] = (sc["Type A"] == sc["Type B"]).astype(int)
stats["matrix_cells"] = len(sc)
stats["matrix_pairs_observed"] = int(mx[mx["Diagonal"] == 0][["Type A", "Type B"]].drop_duplicates().shape[0])
stats["matrix_pairs_never"] = int(len(KEEP) * (len(KEEP) - 1) - stats["matrix_pairs_observed"])
mx = pd.concat([mx, sc], ignore_index=True)
mx["Year"] = mx["Year"].astype("Int64")
mx.to_csv(CLEAN / "hazard_matrix.csv", index=False)
print("hazard_matrix", mx.shape)

# ---------------------------------------------------------------------------
# V18  force-directed node-link diagram
# ---------------------------------------------------------------------------
E_MIN_N, E_MIN_LIFT = 25, 1.5
G = nx.Graph()
for t in KEEP:
    G.add_node(t)
edges = []
for (a, b), n in pairs.items():
    lift = n * NEP / (n_eps_type[a] * n_eps_type[b])
    if n >= E_MIN_N and lift >= E_MIN_LIFT:
        G.add_edge(a, b, weight=np.log2(lift) * np.log10(n))
        edges.append((a, b, n, lift))
stats["network"] = {"nodes": G.number_of_nodes(), "edges": G.number_of_edges(), "isolates": sorted(nx.isolates(G)),
                    "edge_rule": f"pairs in >= {E_MIN_N} episodes with lift >= {E_MIN_LIFT}",
                    "density": round(nx.density(G), 3)}
# Layout: the giant component is laid out on its own (fixed seed) in the main area; small components (pairs) stack in a
# column on the right and isolates sit in a row along the bottom, so far-flung fragments cannot squash the main network.
comps = sorted(nx.connected_components(G), key=len, reverse=True)
giant = G.subgraph(comps[0])
pos = nx.spring_layout(giant, weight="weight", seed=366, k=0.5, iterations=1000)
P = np.array(list(pos.values()))
P = (P - P.mean(0)) / np.abs(P - P.mean(0)).max(0)
pos = {n: np.array([-0.18 + 0.92 * P[i][0], 0.16 + 0.84 * P[i][1]]) for i, n in enumerate(pos)}
small = [c for c in comps[1:] if len(c) > 1]
for j, c in enumerate(small):
    for k, t in enumerate(sorted(c)):
        pos[t] = np.array([0.98, 0.75 - j * 0.55 - k * 0.22])
iso = sorted(nx.isolates(G), key=lambda t: type_cat[t])
for i, t in enumerate(iso):
    pos[t] = np.array([-1.05 + 2.1 * i / max(len(iso) - 1, 1), -0.95])
stats["network"]["giant_component"] = len(comps[0])
stats["network"]["small_components"] = [sorted(c) for c in small]
comm = nx.community.greedy_modularity_communities(G, weight="weight")
stats["network"]["communities"] = [sorted(c) for c in comm if len(c) > 1]
deg = dict(G.degree())
_top = set(sorted(KEEP, key=lambda t: -n_eps_type[t])[:16])
LABELLED = {t for t in KEEP if t in _top or deg[t] >= 3}
stats["network"]["labelled_nodes"] = len(LABELLED)
stats["network"]["top_degree"] = sorted(deg.items(), key=lambda x: -x[1])[:8]

nrows = []
node_counts = mx[(mx["Diagonal"] == 1) & (mx["Scaffold"] == 0)].groupby(["Type A", "Year", "Region", "ENSO Phase"], as_index=False)["Episodes"].sum()
for _, r in node_counts.iterrows():
    x, y = pos[r["Type A"]]
    nrows.append({"Kind": "node", "Node": r["Type A"], "Type A": r["Type A"], "Type B": r["Type A"], "Edge": "", "End": 0, "X": round(x, 4), "Y": round(y, 4),
                  "Category A": type_cat[r["Type A"]], "Category B": type_cat[r["Type A"]], "Year": r["Year"], "Region": r["Region"],
                  "ENSO Phase": r["ENSO Phase"], "Episodes": r["Episodes"], "Decade Lift": np.nan, "Degree": deg[r["Type A"]],
                  "Node Label": r["Type A"] if r["Type A"] in LABELLED else ""})
pair_counts = mx[(mx["Diagonal"] == 0) & (mx["Scaffold"] == 0)]
for a, b, n, lift in edges:
    sub = pair_counts[(pair_counts["Type A"] == a) & (pair_counts["Type B"] == b)]
    for _, r in sub.iterrows():
        for end, t in ((1, a), (2, b)):
            x, y = pos[t]
            nrows.append({"Kind": "edge", "Node": "", "Type A": a, "Type B": b, "Edge": f"{a} + {b}", "End": end, "X": round(x, 4), "Y": round(y, 4),
                          "Category A": type_cat[a], "Category B": type_cat[b], "Year": r["Year"], "Region": r["Region"],
                          "ENSO Phase": r["ENSO Phase"], "Episodes": r["Episodes"], "Decade Lift": round(lift, 2), "Degree": 0, "Node Label": ""})
net = pd.DataFrame(nrows)
net["Decade Episodes"] = net.apply(lambda r: pairs.get((r["Type A"], r["Type B"]), pairs.get((r["Type B"], r["Type A"]), 0))
                                   if r["Kind"] == "edge" else n_eps_type[r["Type A"]], axis=1)
net.to_csv(CLEAN / "hazard_network.csv", index=False)
print("hazard_network", net.shape, stats["network"]["edges"], "edges")

# ---------------------------------------------------------------------------
# V19  episode complexity: 100% stacked bars for episodes, deaths, injuries, damage, joined by flow ribbons
# ---------------------------------------------------------------------------
ep = ev.groupby("Episode ID").agg(Types=("Event Type", "nunique"), Events=("Event ID", "size"), Deaths=("Deaths", "sum"),
                                  Injuries=("Injuries", "sum"), Damage=("Total Damage", "sum"))
ep = ep.join(first[["Year", "Region", "ENSO Phase"]])
main = ev.groupby(["Episode ID", "Hazard Category"]).size().reset_index(name="n").sort_values(["Episode ID", "n"], ascending=[True, False])
ep["Main Hazard"] = main.drop_duplicates("Episode ID").set_index("Episode ID")["Hazard Category"]
ep["Complexity"] = ep["Types"].clip(upper=4)
agg = ep.groupby(["Complexity", "Year", "Region", "ENSO Phase", "Main Hazard"], as_index=False).agg(
    Episodes=("Types", "size"), Events=("Events", "sum"), Deaths=("Deaths", "sum"), Injuries=("Injuries", "sum"),
    Damage=("Damage", "sum"))
BW = 0.17
geom = []                                   # one geometry per complexity class; y is computed in Tableau from the shares
for m in range(4):
    for c_i, (xx, top) in enumerate([(m - BW, 0), (m + BW, 0), (m + BW, 1), (m - BW, 1)]):
        geom.append({"Shape": f"bar{m}", "Corner": c_i + 1, "M": m, "XPos": xx, "Top": top, "Primary": int(m == 0 and c_i == 0)})
    geom.append({"Shape": f"label{m}", "Corner": 1, "M": m, "XPos": m, "Top": 0.5, "Primary": 0})
for m in range(3):
    for c_i, (xx, mm, top) in enumerate([(m + BW, m, 0), (m + 1 - BW, m + 1, 0), (m + 1 - BW, m + 1, 1), (m + BW, m, 1)]):
        geom.append({"Shape": f"flow{m}", "Corner": c_i + 1, "M": mm, "XPos": xx, "Top": top, "Primary": 0})
mk = agg.merge(pd.DataFrame(geom), how="cross")
mk["Complexity Label"] = mk["Complexity"].map({1: "1 type", 2: "2 types", 3: "3 types", 4: "4+ types"})
mk["Fill Key"] = np.where(mk["Shape"].str.startswith("flow"), mk["Complexity Label"] + " (flow)", mk["Complexity Label"])
mk["Kind"] = np.where(mk["Shape"].str.startswith("label"), "label", np.where(mk["Shape"].str.startswith("flow"), "flow", "bar"))
mk.to_csv(CLEAN / "episode_shares.csv", index=False)
t = ep.groupby("Complexity").agg(eps=("Types", "size"), deaths=("Deaths", "sum"), dmg=("Damage", "sum"), inj=("Injuries", "sum"))
stats["complexity"] = {int(k): {"episodes_share": round(v.eps / t.eps.sum(), 3), "deaths_share": round(v.deaths / t.deaths.sum(), 3),
                                "damage_share": round(v.dmg / t.dmg.sum(), 3), "damage_per_episode_M": round(v.dmg / v.eps / 1e6, 2),
                                "deaths_per_100_episodes": round(v.deaths / v.eps * 100, 1)} for k, v in t.iterrows()}
stats["episodes"] = int(len(ep))
stats["compound_share"] = round(float((ep["Types"] > 1).mean()), 3)
top_pairs = sorted(((a, b, n, n * NEP / (n_eps_type[a] * n_eps_type[b])) for (a, b), n in pairs.items() if n >= 50),
                   key=lambda x: -x[3])[:12]
stats["top_lift_pairs"] = [(a, b, n, round(l, 1)) for a, b, n, l in top_pairs]
print("episode_shares", mk.shape)
(CLEAN / "network_stats.json").write_text(json.dumps(stats, indent=1, default=str))
print(json.dumps({k: stats[k] for k in ["network", "complexity", "compound_share", "ring_order_inner_to_outer"]}, indent=1, default=str))
