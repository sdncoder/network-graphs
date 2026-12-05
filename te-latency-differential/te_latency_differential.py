import math
import sys

import matplotlib.pyplot as plt
import networkx as nx
from matplotlib.lines import Line2D
from matplotlib.patches import Circle

ROUTE_FACTOR = 1.3
FIBER_US_PER_KM = 4.9
TARGET = "AWS East"
SAME_POP = "A13"
SOURCE = "A6"
DELTA_LIMIT_RTT_MS = 60.0


LINKS = [
    ("A1", "A2", 3.131),   ("A1", "A3", 9.499),   ("A1", "A4", 9.556),
    ("A2", "A7", 14.054),  ("A2", "A3", 8.507),   ("A3", "A4", 0.130),
    ("A3", "A6", 9.413),   ("A4", "A10", 16.553), ("A4", "A5", 6.667),
    ("A6", "A5", 8.249),   ("A6", "A13", 7.252),  ("A6", "A11", 5.818),
    ("A6", "A9", 6.036),   ("A10", "A13", 0.073), ("A10", "A8", 2.161),
    ("A5", "A7", 2.305),   ("A7", "A9", 7.187),   ("A7", "A12", 9.917),
    ("A13", "A8", 2.234),  ("A9", "A8", 5.433),   ("A9", "A11", 5.432),
    ("A9", "A12", 6.216),  ("A8", "A11", 0.014),  ("A11", "A12", 9.545),
]

CLOUDS = {
    "AWS East": {"A13": 2.239, "A12": 9.542},
    "AWS West": {"A2": 8.386, "A3": 8.763},
}

SITE_POS = {
    "A1": (0.0, 6.0),   "A2": (0.0, 2.0),
    "A3": (4.0, 7.0),   "A4": (4.0, 4.0),
    "A5": (7.0, 2.0),
    "A6": (8.0, 8.0),   "A7": (8.0, 0.0),
    "A8": (11.0, 5.5),  "A9": (11.0, 1.5),
    "A10": (12.0, 9.5),
    "A11": (14.0, 4.5), "A12": (14.0, -0.5),
    "A13": (15.0, 8.5),
}
CLOUD_POS = {"AWS East": (17.6, 4.0), "AWS West": (-2.2, 9.2)}

LABEL_POS = {
    ("A1", "A4"): 0.30, ("A3", "A2"): 0.30, ("A4", "A10"): 0.35,
    ("A13", "A6"): 0.62, ("A11", "A6"): 0.30, ("A6", "A9"): 0.40,
    ("A6", "A5"): 0.55, ("A8", "A13"): 0.30, ("A9", "A8"): 0.40,
}


def build_graph():
    G = nx.Graph()
    for n in SITE_POS:
        G.add_node(n, role="site")
    for a, z, ms in LINKS:
        G.add_edge(a, z, role="backbone", latency_ms=ms)
    for cloud, hubs in CLOUDS.items():
        G.add_node(cloud, role="cloud")
        for hub, ms in hubs.items():
            G.add_edge(cloud, hub, role="cloud", latency_ms=ms)
    return G


def key(u, v):
    return frozenset((u, v))


def link_name(link):
    a, z = sorted(link, key=lambda n: (n.startswith("AWS"),
                                       int(n[1:]) if n[1:].isdigit() else 0))
    return f"{a}-{z}"


def path_cost(G, p):
    return sum(G.edges[a, b]["latency_ms"] for a, b in zip(p, p[1:]))


def diverse_pair(G, src, dst):
    D = nx.DiGraph()
    D.add_node(src, demand=-2)
    D.add_node(dst, demand=2)
    for n in G:
        if n not in (src, dst):
            D.add_edge((n, "in"), (n, "out"), capacity=1, weight=0)

    def tail(n):
        return n if n in (src, dst) else (n, "out")

    def head(n):
        return n if n in (src, dst) else (n, "in")

    for u, v, d in G.edges(data=True):
        w = round(d["latency_ms"] * 1000)
        for a, b in ((u, v), (v, u)):
            if b != src and a != dst:
                D.add_edge(tail(a), head(b), capacity=1, weight=w)

    try:
        flow = nx.min_cost_flow(D)
    except nx.NetworkXUnfeasible:
        return None

    def name(n):
        return n[0] if isinstance(n, tuple) else n

    paths = []
    for _ in range(2):
        path, n = [src], src
        while n != dst:
            nxt = next(m for m, f in flow[n].items() if f > 0)
            flow[n][nxt] -= 1
            n = nxt
            if path[-1] != name(n):
                path.append(name(n))
        paths.append(path)

    paths.sort(key=lambda p: path_cost(G, p))
    return tuple((p, path_cost(G, p)) for p in paths)


def scenarios(G):
    out = [("No failure", "baseline", [])]
    for u, v, d in G.edges(data=True):
        if d["role"] == "cloud" and TARGET not in (u, v):
            continue
        out.append((f"Link {link_name((u, v))}", "link", [(u, v)]))
    return out


def pair_for(H, s, mode):
    if mode == "dual":
        return diverse_pair(H, s, TARGET)
    if not H.has_edge(SAME_POP, TARGET):
        return None
    onramp = H.edges[SAME_POP, TARGET]["latency_ms"]
    B = H.copy()
    B.remove_nodes_from(CLOUDS)
    pair = diverse_pair(B, s, SAME_POP)
    if pair is None:
        return None
    (pa, ca), (pb, cb) = pair
    return ((pa + [TARGET], ca + onramp), (pb + [TARGET], cb + onramp))


def run_tests(G, mode):
    rows = []
    for scen, kind, failed in scenarios(G):
        H = G.copy()
        H.remove_edges_from(failed)
        for s in SITE_POS:
            if mode == "single" and s == SAME_POP:
                continue
            pair = pair_for(H, s, mode)
            row = dict(scenario=scen, kind=kind, failed=failed, site=s,
                       pair=pair, mode=mode)
            if pair:
                (pa, ca), (pb, cb) = pair
                row["delta_rtt"] = 2 * (cb - ca)
                row["over"] = row["delta_rtt"] > DELTA_LIMIT_RTT_MS
            else:
                row["delta_rtt"] = None
                row["over"] = False
            rows.append(row)
    return rows


MODE_NAME = {
    "single": f"Single POP: A and B both egress at {SAME_POP}",
    "dual": "Dual POP: A and B egress at " + " and ".join(CLOUDS[TARGET]),
}


MODE_SHORT = {
    "single": f"Single POP ({SAME_POP})",
    "dual": "Dual POP (" + " + ".join(CLOUDS[TARGET]) + ")",
}


def report_mode(G, rows, w):
    mode = rows[0]["mode"]
    w(MODE_NAME[mode])
    w("-" * 64)
    w("No failure (RTT)")
    w(f"  {'Site':<5}{'A ms':>7}{'B ms':>7}{'Delta':>7}  Paths")
    base = [r for r in rows if r["kind"] == "baseline"]
    for r in sorted(base, key=lambda r: -(r["delta_rtt"] or 0)):
        if r["pair"] is None:
            w(f"  {r['site']:<5} no diverse pair")
            continue
        (pa, ca), (pb, cb) = r["pair"]
        w(f"  {r['site']:<5}{2*ca:7.1f}{2*cb:7.1f}{r['delta_rtt']:7.1f}"
          f"  A: {' -> '.join(pa)}")
        w(f"  {'':<26}B: {' -> '.join(pb)}")
    w("")

    over = sorted((r for r in rows if r["over"]),
                  key=lambda r: -r["delta_rtt"])
    w(f"Link failures over {DELTA_LIMIT_RTT_MS:.0f} ms RTT delta: {len(over)}")
    for r in over:
        (pa, ca), (pb, cb) = r["pair"]
        w(f"  {r['scenario']:<16} site {r['site']:<4} "
          f"delta {r['delta_rtt']:5.1f} ms   "
          f"(A {2*ca:5.1f} ms, B {2*cb:5.1f} ms)")
        w(f"      A: {' -> '.join(pa)}")
        w(f"      B: {' -> '.join(pb)}")
    w("")

    lost = [r for r in rows if r["pair"] is None]
    w(f"Link failures that leave a site with no diverse pair: {len(lost)}")
    by_scen = {}
    for r in lost:
        by_scen.setdefault(r["scenario"], []).append(r["site"])
    for scen, sites in by_scen.items():
        w(f"  {scen:<18} {', '.join(sites)}")
    w("")

    w("Worst A/B RTT delta per scenario")
    w(f"  {'Scenario':<18}{'Site':<6}{'Delta ms':>9}")
    for scen, kind, _ in scenarios(G):
        rs = [r for r in rows if r["scenario"] == scen and r["pair"]]
        if not rs:
            w(f"  {scen:<18}{'-':<6}{'no pair':>9}")
            continue
        top = max(rs, key=lambda r: r["delta_rtt"])
        flag = "  OVER" if top["over"] else ""
        w(f"  {scen:<18}{top['site']:<6}{top['delta_rtt']:9.1f}{flag}")
    w("")


def source_pairs(G, src, mode):
    B = G.copy()
    B.remove_nodes_from(CLOUDS)
    onramp = CLOUDS[TARGET]

    def paths(pop):
        out = []
        for p in nx.all_simple_paths(B, src, pop):
            if mode == "dual" and any(n in CLOUDS[TARGET] for n in p[1:-1]):
                continue
            out.append((path_cost(B, p) + onramp[pop], p + [TARGET]))
        return out

    def edges(p):
        return {key(a, b) for a, b in zip(p, p[1:])}

    def diverse(p, q):
        if mode == "single":
            return not (set(p[1:-2]) & set(q[1:-2])) and \
                not ((edges(p) & edges(q)) - {key(SAME_POP, TARGET)})
        return not (set(p[1:-1]) & set(q[1:-1])) and \
            not (edges(p) & edges(q))

    if mode == "single":
        p13 = paths(SAME_POP)
        cands = [(a, b) for i, a in enumerate(p13) for b in p13[i + 1:]]
    else:
        pops = list(CLOUDS[TARGET])
        cands = [(a, b) for a in paths(pops[0]) for b in paths(pops[1])]
    pairs = []
    for a, b in cands:
        if diverse(a[1], b[1]):
            lo, hi = sorted([a, b])
            pairs.append(dict(
                scenario="No failure", kind="baseline", failed=[], site=src,
                mode=mode, over=False, delta_rtt=2 * (hi[0] - lo[0]),
                pair=((lo[1], lo[0]), (hi[1], hi[0]))))
    return pairs


def hops(r):
    return len(r["pair"][0][0]) + len(r["pair"][1][0])


def delta_key(r):
    return (round(r["delta_rtt"], 6), round(r["pair"][1][1], 6), hops(r))


def lowest_latency(pairs):
    return min(pairs, key=lambda r: (
        round(r["pair"][0][1] + r["pair"][1][1], 6), hops(r)))


def lowest_delta(pairs):
    return min(pairs, key=delta_key)


def sequential_pair(G, src, mode):
    if mode == "single":
        H = G.copy()
        H.remove_nodes_from(CLOUDS)
        dst, extra = SAME_POP, CLOUDS[TARGET][SAME_POP]
    else:
        H = G.copy()
        H.remove_nodes_from([c for c in CLOUDS if c != TARGET])
        dst, extra = TARGET, 0.0
    pa = nx.shortest_path(H, src, dst, weight="latency_ms")
    R = H.copy()
    R.remove_edges_from(zip(pa, pa[1:]))
    interior = pa[1:-1]
    if mode == "dual":
        interior = [n for n in pa[1:] if n != TARGET]
    R.remove_nodes_from(interior)
    pb = nx.shortest_path(R, src, dst, weight="latency_ms")
    ca, cb = path_cost(H, pa) + extra, path_cost(H, pb) + extra
    if mode == "single":
        pa, pb = pa + [TARGET], pb + [TARGET]
    return dict(scenario="No failure", kind="baseline", failed=[], site=src,
                mode=mode, over=False, delta_rtt=2 * (cb - ca),
                pair=((pa, ca), (pb, cb)))


def report_sequential(G, w):
    w(f"Source {SOURCE}: lowest-latency Path A, then lowest-latency Path B "
      "diverse from A (no failure, RTT)")
    w("-" * 64)
    for mode in ("single", "dual"):
        r = sequential_pair(G, SOURCE, mode)
        (pa, ca), (pb, cb) = r["pair"]
        w(f"{MODE_SHORT[mode]:<22} delta {r['delta_rtt']:6.2f} ms  "
          f"A {2*ca:5.1f} ms  B {2*cb:5.1f} ms")
        w(f"      A: {' -> '.join(pa)}")
        w(f"      B: {' -> '.join(pb)}")
    w("")


def report_source(G, w):
    w(f"Source {SOURCE}: lowest-latency vs. lowest-delta diverse pair "
      f"(no failure, RTT)")
    w("-" * 64)
    for mode in ("single", "dual"):
        pairs = source_pairs(G, SOURCE, mode)
        w(f"{MODE_NAME[mode]}  ({len(pairs)} diverse pairs)")
        for label, r in (("Lowest latency", lowest_latency(pairs)),
                         ("Lowest delta", lowest_delta(pairs))):
            (pa, ca), (pb, cb) = r["pair"]
            w(f"  {label:<15} delta {r['delta_rtt']:6.2f} ms  "
              f"A {2*ca:5.1f} ms  B {2*cb:5.1f} ms")
            w(f"      A: {' -> '.join(pa)}")
            w(f"      B: {' -> '.join(pb)}")
        w("  Five lowest-delta pairs")
        for r in sorted(pairs, key=delta_key)[:5]:
            (pa, ca), (pb, cb) = r["pair"]
            w(f"    {r['delta_rtt']:6.2f}  A {2*ca:5.1f} {'-'.join(pa)}"
              f"   B {2*cb:5.1f} {'-'.join(pb)}")
        w("")


def report(G, single, dual):
    L = []
    w = L.append
    w("Traffic-engineered latency differential analysis: diverse A/B paths "
      f"to {TARGET}")
    w("=" * 64)
    w(f"Sites: {len(SITE_POS)}   Backbone links: {len(LINKS)}   "
      f"{TARGET} on-ramps: {', '.join(CLOUDS[TARGET])}")
    w(f"Threshold: A/B round-trip delta > {DELTA_LIMIT_RTT_MS:.0f} ms")
    w("Best path = lowest latency. Latency is estimated fiber propagation; "
      "RTT = 2 x one-way.")
    w("")
    report_source(G, w)
    report_sequential(G, w)
    report_mode(G, single, w)
    report_mode(G, dual, w)
    return "\n".join(L) + "\n"



CLOUD_FILL, CLOUD_EDGE, CLOUD_LINK = "#e6e6e6", "#7a7a7a", "#2f6fb5"
DARK, GREY, FAIL = "#1f1f1f", "#c4c4c4", "#d62728"
PATH_A, PATH_B = "#2ca02c", "#1f5fbf"
SHARED = "#7b3fa0"


def pos_all():
    return {**SITE_POS, **CLOUD_POS}


def fmt_ms(ms):
    return f"{ms:.2f} ms" if ms < 1 else f"{ms:.1f} ms"


def draw_cloud(ax, xy, label, scale=0.6):
    x, y = xy
    puffs = [(-0.55, -0.05, 0.42), (0.0, 0.18, 0.55), (0.55, 0.0, 0.45),
             (-0.25, -0.25, 0.40), (0.30, -0.25, 0.40)]
    puffs = [(dx * scale, dy * scale, r * scale) for dx, dy, r in puffs]
    for dx, dy, r in puffs:
        ax.add_patch(Circle((x + dx, y + dy), r, fc=CLOUD_EDGE, ec="none",
                            zorder=3))
    for dx, dy, r in puffs:
        ax.add_patch(Circle((x + dx, y + dy), r - 0.04, fc=CLOUD_FILL,
                            ec="none", zorder=3.1))
    ax.text(x, y - 0.02, label, ha="center", va="center", fontsize=7.5,
            fontweight="bold", color="#4a4a4a", zorder=4)


def edge_label(ax, pos, u, v, ms, color, fontsize=8.5):
    t = LABEL_POS.get((u, v))
    if t is None:
        t = LABEL_POS.get((v, u))
        t = 0.5 if t is None else 1 - t
    x = pos[u][0] + (pos[v][0] - pos[u][0]) * t
    y = pos[u][1] + (pos[v][1] - pos[u][1]) * t
    ax.text(x, y, fmt_ms(ms), fontsize=fontsize, color=color, ha="center",
            va="center", zorder=5,
            bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=color, lw=0.6))


def site_labels(ax, pos, nodes, color=DARK, fontsize=8):
    for n in nodes:
        x, y = pos[n]
        ax.text(x, y, n, ha="center", va="center", fontsize=fontsize,
                fontweight="bold", color=color, zorder=6)


def footer():
    return (f"Latency = great-circle distance × {ROUTE_FACTOR} route factor × "
            f"{FIBER_US_PER_KM} µs/km fiber propagation (one-way), excludes "
            "equipment and queueing delay.   AWS East (us-east-1) homed to "
            f"{', '.join(CLOUDS['AWS East'])}   ·   AWS West (us-west-2) homed "
            f"to {', '.join(CLOUDS['AWS West'])}")


def draw_model(G, out):
    pos = pos_all()
    sites = [n for n, d in G.nodes(data=True) if d["role"] == "site"]
    bb = [(u, v) for u, v, d in G.edges(data=True) if d["role"] == "backbone"]
    cl = [(u, v) for u, v, d in G.edges(data=True) if d["role"] == "cloud"]

    fig, ax = plt.subplots(figsize=(18, 11))
    ax.set_aspect("equal")
    nx.draw_networkx_edges(G, pos, edgelist=cl, ax=ax, edge_color=CLOUD_LINK,
                           width=1.8)
    nx.draw_networkx_edges(G, pos, edgelist=bb, ax=ax, edge_color=DARK,
                           width=2.2)
    nx.draw_networkx_nodes(G, pos, nodelist=sites, ax=ax, node_size=620,
                           node_color="white", edgecolors=DARK, linewidths=2.0)
    site_labels(ax, pos, sites)
    for c in CLOUDS:
        draw_cloud(ax, pos[c], c)
    for u, v in bb + cl:
        col = CLOUD_LINK if G.edges[u, v]["role"] == "cloud" else DARK
        edge_label(ax, pos, u, v, G.edges[u, v]["latency_ms"], col)

    ax.set_title("Traffic-engineered latency differential analysis — "
                 "13-site backbone + AWS East / West "
                 "(estimated one-way latency)",
                 fontsize=15, pad=14)
    fig.text(0.5, 0.02, footer(), ha="center", fontsize=9, color="#555555")
    ax.axis("off")
    ax.margins(0.05)
    plt.tight_layout(rect=(0, 0.04, 1, 1))
    plt.savefig(out, dpi=200, facecolor="white")
    plt.close(fig)
    print(f"Saved {out}")


def draw_case(ax, G, r):
    pos = pos_all()
    sites = [n for n, d in G.nodes(data=True) if d["role"] == "site"]
    (pa, ca), (pb, cb) = r["pair"]
    ea = list(zip(pa, pa[1:]))
    eb = list(zip(pb, pb[1:]))
    failed = r["failed"]
    on_path = set(pa) | set(pb)

    up = [e for e in G.edges() if key(*e) not in {key(*f) for f in failed}]
    nx.draw_networkx_edges(G, pos, edgelist=up, ax=ax, edge_color=GREY,
                           width=1.4)
    nx.draw_networkx_edges(G, pos, edgelist=failed, ax=ax, edge_color=FAIL,
                           width=2.5, style="dashed")
    for u, v in failed:
        mx = (pos[u][0] + pos[v][0]) / 2
        my = (pos[u][1] + pos[v][1]) / 2
        ax.text(mx, my, "✕", color=FAIL, fontsize=20, fontweight="bold",
                ha="center", va="center", zorder=7)
    shared = [e for e in ea if key(*e) in {key(*f) for f in eb}]
    ea_only = [e for e in ea if e not in shared]
    eb_only = [e for e in eb if key(*e) not in {key(*f) for f in shared}]
    nx.draw_networkx_edges(G, pos, edgelist=ea_only, ax=ax,
                           edge_color=PATH_A, width=4.5)
    nx.draw_networkx_edges(G, pos, edgelist=eb_only, ax=ax,
                           edge_color=PATH_B, width=4.5)
    nx.draw_networkx_edges(G, pos, edgelist=shared, ax=ax,
                           edge_color=SHARED, width=6)
    ea, eb = ea_only, eb_only
    off = [n for n in sites if n not in on_path]
    on = [n for n in sites if n in on_path]
    nx.draw_networkx_nodes(G, pos, nodelist=off, ax=ax, node_size=420,
                           node_color="white", edgecolors=GREY, linewidths=1.6)
    nx.draw_networkx_nodes(G, pos, nodelist=on, ax=ax, node_size=560,
                           node_color="white", edgecolors=DARK, linewidths=2.4)
    nx.draw_networkx_nodes(G, pos, nodelist=[r["site"]], ax=ax, node_size=760,
                           node_color="#fff3b0", edgecolors=DARK,
                           linewidths=2.8)
    site_labels(ax, pos, off, color="#9a9a9a", fontsize=7)
    site_labels(ax, pos, on, fontsize=7.5)
    for c in CLOUDS:
        draw_cloud(ax, pos[c], c, scale=0.5)
    for (u, v) in ea:
        edge_label(ax, pos, u, v, G.edges[u, v]["latency_ms"], PATH_A, 7)
    for (u, v) in eb:
        edge_label(ax, pos, u, v, G.edges[u, v]["latency_ms"], PATH_B, 7)
    for (u, v) in shared:
        edge_label(ax, pos, u, v, G.edges[u, v]["latency_ms"], SHARED, 7)

    box = (f"A  {2*ca:5.1f} ms RTT  {' → '.join(pa)}\n"
           f"B  {2*cb:5.1f} ms RTT  {' → '.join(pb)}\n"
           f"Delta  {r['delta_rtt']:.1f} ms RTT")
    ax.text(0.01, 0.02, box, transform=ax.transAxes, family="monospace",
            fontsize=8.5, va="bottom",
            bbox=dict(boxstyle="round,pad=0.45", fc="white", ec="#777777"))
    what = "No failure" if r["kind"] == "baseline" \
        else f"{r['scenario']} down"
    ax.set_title(f"{what} — site {r['site']}: "
                 f"{r['delta_rtt']:.1f} ms RTT delta", fontsize=11.5, pad=8)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.margins(0.04)


def legend_handles(mode, failed=False):
    h = [Line2D([], [], color=PATH_A, lw=4, label="Path A (faster)"),
         Line2D([], [], color=PATH_B, lw=4, label="Path B (slower)")]
    if mode == "single":
        h.append(Line2D([], [], color=SHARED, lw=5,
                        label=f"Shared egress ({SAME_POP} on-ramp)"))
    if failed:
        h.append(Line2D([], [], color=FAIL, lw=2.5, ls="--",
                        label="Failed link"))
    return h


def draw_source(G, mode, out):
    pairs = source_pairs(G, SOURCE, mode)
    picks = (("Lowest latency", lowest_latency(pairs)),
             ("Lowest delta", lowest_delta(pairs)))
    fig, axes = plt.subplots(1, 2, figsize=(22, 7.8))
    for ax, (label, r) in zip(axes, picks):
        draw_case(ax, G, r)
        ax.set_title(f"{label}: {r['delta_rtt']:.1f} ms RTT delta",
                     fontsize=13, pad=8)
    fig.legend(handles=legend_handles(mode), loc="lower right",
               bbox_to_anchor=(0.995, 0.03), fontsize=10)
    fig.suptitle(f"{SOURCE} to {TARGET}, {MODE_SHORT[mode]}, no failure: "
                 "lowest-latency vs. lowest-delta diverse A/B pair",
                 fontsize=16, y=0.99)
    fig.text(0.5, 0.01,
             "Every diverse pair from the source was enumerated. "
             "RTT = 2 × estimated one-way fiber propagation.",
             ha="center", fontsize=10, color="#555555")
    plt.tight_layout(rect=(0, 0.03, 1, 0.95))
    plt.savefig(out, dpi=170, facecolor="white")
    plt.close(fig)
    print(f"Saved {out}")


def draw_sequential(G, out):
    fig, axes = plt.subplots(1, 2, figsize=(22, 7.8))
    for ax, mode in zip(axes, ("single", "dual")):
        r = sequential_pair(G, SOURCE, mode)
        draw_case(ax, G, r)
        ax.set_title(f"{MODE_SHORT[mode]}: {r['delta_rtt']:.1f} ms RTT delta",
                     fontsize=13, pad=8)
    fig.legend(handles=legend_handles("single"), loc="lower right",
               bbox_to_anchor=(0.995, 0.03), fontsize=10)
    fig.suptitle(f"{SOURCE} to {TARGET}, no failure: lowest-latency Path A, "
                 "then lowest-latency Path B diverse from A",
                 fontsize=16, y=0.99)
    fig.text(0.5, 0.01,
             "Path A = lowest-latency path. Path B = lowest-latency path after "
             "removing Path A's links and transit sites. "
             "RTT = 2 × estimated one-way fiber propagation.",
             ha="center", fontsize=10, color="#555555")
    plt.tight_layout(rect=(0, 0.03, 1, 0.95))
    plt.savefig(out, dpi=170, facecolor="white")
    plt.close(fig)
    print(f"Saved {out}")


def draw_over(G, rows, out):
    mode = rows[0]["mode"]
    over = sorted((r for r in rows if r["over"]),
                  key=lambda r: -r["delta_rtt"])
    if not over:
        print("No failures over the threshold; skipping", out)
        return
    n = len(over)
    cols = 1 if n == 1 else 2
    nrows = math.ceil(n / cols)
    size = (14, 9.2) if n == 1 else (11 * cols, 7.2 * nrows)
    fig, axes = plt.subplots(nrows, cols, figsize=size, squeeze=False)
    for ax, r in zip(axes.flat, over):
        draw_case(ax, G, r)
    for ax in list(axes.flat)[n:]:
        ax.axis("off")
    fig.legend(handles=legend_handles(mode, failed=True), loc="lower right",
               bbox_to_anchor=(0.995, 0.025), fontsize=10)
    fig.suptitle(f"{MODE_SHORT[mode]}: link failures over "
                 f"{DELTA_LIMIT_RTT_MS:.0f} ms A/B round-trip delta "
                 f"({n} case{'s' if n > 1 else ''})", fontsize=15, y=0.995)
    fig.text(0.5, 0.005,
             "Lowest-latency diverse pair recomputed after each failure. "
             "RTT = 2 × estimated one-way fiber propagation.",
             ha="center", fontsize=10, color="#555555")
    plt.tight_layout(rect=(0, 0.015, 1, 0.94))
    plt.savefig(out, dpi=170, facecolor="white")
    plt.close(fig)
    print(f"Saved {out}")


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "."
    name = "te_latency_differential"

    G = build_graph()
    single = run_tests(G, "single")
    dual = run_tests(G, "dual")
    text = report(G, single, dual)
    print(text)
    with open(f"{out_dir}/report.txt", "w", encoding="utf-8") as f:
        f.write(text)

    draw_model(G, f"{out_dir}/{name}_model.png")
    tag = SOURCE.lower()
    draw_source(G, "single", f"{out_dir}/{name}_{tag}_single_pop.png")
    draw_source(G, "dual", f"{out_dir}/{name}_{tag}_dual_pop.png")
    draw_sequential(G, f"{out_dir}/{name}_{tag}_sequential.png")
    draw_over(G, single, f"{out_dir}/{name}_fail_single_pop.png")
    draw_over(G, dual, f"{out_dir}/{name}_fail_dual_pop.png")


if __name__ == "__main__":
    main()
