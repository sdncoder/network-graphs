"""
Traffic-engineered latency differential analysis (NetworkX), sanitized

A 13-site backbone core with two AWS cloud on-ramps (formerly "backbone6").
Sites are anonymized as A1-A13, numbered west to east (then north to south)
across the schematic.

  - AWS East homed to A13 and A12
  - AWS West homed to A3 and A2

The model first finds, with no failure, each site's best (lowest-latency)
pair of diverse A/B paths to AWS East and the latency differential between
them, two ways: with A and B on different AWS East on-ramps, and with both
egressing at the same POP (A13). It then fails each link one at a time. After every failure it finds, for
each site, the best pair of diverse A/B paths to AWS East on what is left of
the network, and flags every pair whose round-trip latency delta (B - A) is
over 60 ms.

Latency
  Each link carries an estimated one-way latency, pre-computed from the real
  site locations (not published) with:

    latency_ms = great_circle_km * ROUTE_FACTOR * FIBER_US_PER_KM / 1000

  - ROUTE_FACTOR   : fiber path is longer than the straight line (1.3)
  - FIBER_US_PER_KM: light in single-mode fiber, ~4.9 us/km (n ~= 1.468)
  - Propagation only: excludes equipment, queueing and serialization delay
  - AWS links are measured to an assumed region: AWS East = us-east-1,
    AWS West = us-west-2
  - RTT = 2 x one-way

Diverse A/B paths
  The lowest-total-latency pair of paths from a site to AWS East that share
  no links, no transit sites and no AWS on-ramp (Suurballe-style min-cost
  flow on a node-split graph). Path A is the faster, Path B the slower;
  delta = B - A.

Outputs
  1. te_latency_differential_model.png - topology with latency on every link
  2. te_latency_differential_baseline.png - no failure: the site with the
     largest A/B RTT delta
  3. te_latency_differential_same_pop.png - no failure, A and B both
     egress at A13: the site with the largest A/B RTT delta
  4. te_latency_differential_worst.png - every link failure that pushes a
     site's A/B RTT delta over the threshold, one panel per case
  5. report.txt                        - full test results

Usage
  pip install networkx matplotlib
  python te_latency_differential.py [model.png] [baseline.png]
         [same_pop.png] [worst.png] [report.txt]
"""

import math
import sys

import matplotlib.pyplot as plt
import networkx as nx
from matplotlib.lines import Line2D
from matplotlib.patches import Circle

ROUTE_FACTOR = 1.3
FIBER_US_PER_KM = 4.9
TARGET = "AWS East"
SAME_POP = "A13"            # egress POP for the same-POP analysis
DELTA_LIMIT_RTT_MS = 60.0

# ---------------------------------------------------------------- data

# Backbone links: (site, site, estimated one-way latency in ms)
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

# AWS on-ramps: cloud -> {homing site: estimated one-way latency in ms}
CLOUDS = {
    "AWS East": {"A13": 2.239, "A12": 9.542},
    "AWS West": {"A2": 8.386, "A3": 8.763},
}

# Schematic positions (not geographic)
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

# Where along a link to place its latency label (0.5 = middle); shifted off
# the midpoint where two links cross.
LABEL_POS = {
    ("A1", "A4"): 0.30, ("A3", "A2"): 0.30, ("A4", "A10"): 0.35,
    ("A13", "A6"): 0.62, ("A11", "A6"): 0.30, ("A6", "A9"): 0.40,
    ("A6", "A5"): 0.55, ("A8", "A13"): 0.30, ("A9", "A8"): 0.40,
}

# ---------------------------------------------------------------- graph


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
    """Lowest-total-latency pair of paths src -> dst sharing no links or
    intermediate nodes (Suurballe via min-cost flow on a node-split graph).
    Returns ((path_a, ms_a), (path_b, ms_b)) or None if no such pair."""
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
        w = round(d["latency_ms"] * 1000)            # integer microseconds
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


# ---------------------------------------------------------------- tests


def scenarios(G):
    """(name, kind, [failed links]) for baseline and every single link."""
    out = [("No failure", "baseline", [])]
    for u, v, d in G.edges(data=True):
        if d["role"] == "cloud" and TARGET not in (u, v):
            continue                     # AWS West links don't affect East
        out.append((f"Link {link_name((u, v))}", "link", [(u, v)]))
    return out


def run_tests(G):
    """One row per (scenario, site)."""
    rows = []
    for scen, kind, failed in scenarios(G):
        H = G.copy()
        H.remove_edges_from(failed)
        for s in SITE_POS:
            pair = diverse_pair(H, s, TARGET)
            row = dict(scenario=scen, kind=kind, failed=failed, site=s,
                       pair=pair)
            if pair:
                (pa, ca), (pb, cb) = pair
                row["delta_rtt"] = 2 * (cb - ca)
                row["over"] = row["delta_rtt"] > DELTA_LIMIT_RTT_MS
            else:
                row["delta_rtt"] = None
                row["over"] = False
            rows.append(row)
    return rows


def same_pop_rows(G, pop=SAME_POP):
    """No failure, both paths egress to AWS East at one POP.

    For each site, the best pair of diverse backbone paths to `pop`, then
    both paths take the pop's AWS East on-ramp. The on-ramp is shared, so
    the delta is set only by the backbone legs."""
    H = G.copy()
    H.remove_nodes_from(CLOUDS)
    onramp = CLOUDS[TARGET][pop]
    rows = []
    for s in SITE_POS:
        if s == pop:
            continue                 # the POP itself has no backbone legs
        pair = diverse_pair(H, s, pop)
        if pair is None:
            rows.append(dict(site=s, pair=None, delta_rtt=None))
            continue
        (pa, ca), (pb, cb) = pair
        rows.append(dict(
            scenario="No failure", kind="same_pop", failed=[], site=s,
            pair=((pa + [TARGET], ca + onramp), (pb + [TARGET], cb + onramp)),
            delta_rtt=2 * (cb - ca), over=False))
    return rows


def report(G, rows, same_rows):
    L = []
    w = L.append
    w("Traffic-engineered latency differential analysis: diverse A/B paths to AWS East")
    w("=" * 64)
    w(f"Sites: {len(SITE_POS)}   Backbone links: {len(LINKS)}   "
      f"AWS East on-ramps: {', '.join(CLOUDS[TARGET])}")
    w(f"Threshold: A/B round-trip delta > {DELTA_LIMIT_RTT_MS:.0f} ms")
    w("Latency is estimated fiber propagation; RTT = 2 x one-way.")
    w("")

    w("Baseline (no failure): diverse A/B paths, RTT")
    w(f"  {'Site':<5}{'A ms':>7}{'B ms':>7}{'Delta':>7}")
    for r in rows:
        if r["kind"] != "baseline":
            continue
        (pa, ca), (pb, cb) = r["pair"]
        w(f"  {r['site']:<5}{2*ca:7.1f}{2*cb:7.1f}{r['delta_rtt']:7.1f}")
    w("")

    w(f"Same POP (no failure): both paths egress to {TARGET} at "
      f"{SAME_POP}, RTT")
    w(f"  {'Site':<5}{'A ms':>7}{'B ms':>7}{'Delta':>7}"
      f"{'Split':>7}  (Split = delta with A/B on different on-ramps)")
    split = {r["site"]: r["delta_rtt"] for r in rows
             if r["kind"] == "baseline"}
    for r in sorted(same_rows, key=lambda r: -(r["delta_rtt"] or 0)):
        if r["pair"] is None:
            w(f"  {r['site']:<5} no diverse pair to {SAME_POP}")
            continue
        (pa, ca), (pb, cb) = r["pair"]
        w(f"  {r['site']:<5}{2*ca:7.1f}{2*cb:7.1f}{r['delta_rtt']:7.1f}"
          f"{split[r['site']]:7.1f}")
    for r in sorted(same_rows, key=lambda r: -(r["delta_rtt"] or 0)):
        if r["pair"] is None:
            continue
        (pa, ca), (pb, cb) = r["pair"]
        w(f"  {r['site']:<5}A: {' -> '.join(pa)}")
        w(f"       B: {' -> '.join(pb)}")
    w(f"  {SAME_POP} is the egress POP itself and is not listed. Both paths "
      f"share the {SAME_POP}-{TARGET} on-ramp, so a single on-ramp or "
      f"{SAME_POP} failure takes down A and B.")
    w("")

    over = sorted((r for r in rows if r["over"]),
                  key=lambda r: -r["delta_rtt"])
    w(f"Failures that push A/B RTT delta over {DELTA_LIMIT_RTT_MS:.0f} ms: "
      f"{len(over)}")
    for r in over:
        (pa, ca), (pb, cb) = r["pair"]
        w(f"  {r['scenario']:<12} site {r['site']:<4} "
          f"delta {r['delta_rtt']:5.1f} ms   "
          f"(A {2*ca:5.1f} ms, B {2*cb:5.1f} ms)")
        w(f"      A: {' -> '.join(pa)}")
        w(f"      B: {' -> '.join(pb)}")
    w("")

    lost = [r for r in rows if r["pair"] is None]
    w(f"Failures that leave a site with no diverse pair to AWS East: "
      f"{len(lost)}")
    by_scen = {}
    for r in lost:
        by_scen.setdefault(r["scenario"], []).append(r["site"])
    for scen, sites in by_scen.items():
        w(f"  {scen:<18} {', '.join(sites)}")
    w("")

    w("Worst A/B RTT delta per failure (all scenarios)")
    w(f"  {'Scenario':<18}{'Site':<6}{'Delta ms':>9}")
    for scen, kind, _ in scenarios(G):
        rs = [r for r in rows if r["scenario"] == scen and r["pair"]]
        if not rs:
            continue
        top = max(rs, key=lambda r: r["delta_rtt"])
        flag = "  OVER" if top["over"] else ""
        w(f"  {scen:<18}{top['site']:<6}{top['delta_rtt']:9.1f}{flag}")
    return "\n".join(L) + "\n"

# ---------------------------------------------------------------- drawing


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
    """One failure case: failed links, Path A, Path B, RTT delta."""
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


def draw_baseline(G, rows, out):
    """No failure: the site with the largest A/B RTT delta."""
    base = [r for r in rows if r["kind"] == "baseline" and r["pair"]]
    top = max(base, key=lambda r: r["delta_rtt"])
    fig, ax = plt.subplots(figsize=(14, 9))
    draw_case(ax, G, top)
    ax.set_title("")
    fig.legend(handles=[
        Line2D([], [], color=PATH_A, lw=4, label="Path A (faster)"),
        Line2D([], [], color=PATH_B, lw=4, label="Path B (slower)"),
    ], loc="upper right", fontsize=10)
    fig.suptitle(f"No-failure analysis: largest diverse A/B round-trip delta "
                 f"to {TARGET} — {top['site']} ({top['delta_rtt']:.1f} ms)",
                 fontsize=14)
    fig.text(0.5, 0.01,
             "Best (lowest-latency) diverse pair per site, all links up. "
             "Diverse = no shared links, transit sites or AWS on-ramp. "
             "RTT = 2 × estimated one-way fiber propagation.",
             ha="center", fontsize=9.5, color="#555555")
    plt.tight_layout(rect=(0, 0.03, 1, 0.96))
    plt.savefig(out, dpi=180, facecolor="white")
    plt.close(fig)
    print(f"Saved {out}")


def draw_same_pop(G, same_rows, out):
    """No failure, both paths egress at SAME_POP: largest A/B RTT delta."""
    top = max((r for r in same_rows if r["pair"]),
              key=lambda r: r["delta_rtt"])
    fig, ax = plt.subplots(figsize=(14, 9))
    draw_case(ax, G, top)
    ax.set_title("")
    fig.legend(handles=[
        Line2D([], [], color=PATH_A, lw=4, label="Path A (faster)"),
        Line2D([], [], color=PATH_B, lw=4, label="Path B (slower)"),
        Line2D([], [], color=SHARED, lw=5,
               label=f"Shared egress ({SAME_POP} on-ramp)"),
    ], loc="lower right", bbox_to_anchor=(0.99, 0.04), fontsize=10)
    fig.suptitle(f"Same-POP egress at {SAME_POP} (no failure): largest A/B "
                 f"round-trip delta — {top['site']} "
                 f"({top['delta_rtt']:.1f} ms)", fontsize=14)
    fig.text(0.5, 0.01,
             f"Best diverse backbone pair per site to {SAME_POP}, all links "
             f"up; both paths share the {SAME_POP}-{TARGET} on-ramp. "
             "RTT = 2 × estimated one-way fiber propagation.",
             ha="center", fontsize=9.5, color="#555555")
    plt.tight_layout(rect=(0, 0.03, 1, 0.96))
    plt.savefig(out, dpi=180, facecolor="white")
    plt.close(fig)
    print(f"Saved {out}")


def draw_over(G, rows, out):
    over = sorted((r for r in rows if r["over"]),
                  key=lambda r: -r["delta_rtt"])
    if not over:
        print("No failures over the threshold; skipping", out)
        return
    n = len(over)
    cols = 1 if n == 1 else 2
    nrows = math.ceil(n / cols)
    fig, axes = plt.subplots(nrows, cols, figsize=(11 * cols, 7.2 * nrows),
                             squeeze=False)
    for ax, r in zip(axes.flat, over):
        draw_case(ax, G, r)
    for ax in list(axes.flat)[n:]:
        ax.axis("off")

    fig.legend(handles=[
        Line2D([], [], color=PATH_A, lw=4, label="Path A (faster)"),
        Line2D([], [], color=PATH_B, lw=4, label="Path B (slower)"),
        Line2D([], [], color=FAIL, lw=2.5, ls="--", label="Failed link"),
    ], loc="upper right", fontsize=11)
    fig.suptitle(f"Failures that push the diverse A/B round-trip delta to "
                 f"{TARGET} over {DELTA_LIMIT_RTT_MS:.0f} ms ({n} cases)",
                 fontsize=16, y=0.995)
    fig.text(0.5, 0.005,
             "Diverse = no shared links, transit sites or AWS on-ramp, "
             "recomputed after each failure. RTT = 2 × estimated one-way "
             "fiber propagation.",
             ha="center", fontsize=10, color="#555555")
    plt.tight_layout(rect=(0, 0.015, 1, 0.97))
    plt.savefig(out, dpi=170, facecolor="white")
    plt.close(fig)
    print(f"Saved {out}")

# ---------------------------------------------------------------- main


def main():
    out_model = sys.argv[1] if len(sys.argv) > 1 \
        else "te_latency_differential_model.png"
    out_base = sys.argv[2] if len(sys.argv) > 2 \
        else "te_latency_differential_baseline.png"
    out_same = sys.argv[3] if len(sys.argv) > 3 \
        else "te_latency_differential_same_pop.png"
    out_worst = sys.argv[4] if len(sys.argv) > 4 \
        else "te_latency_differential_worst.png"
    out_report = sys.argv[5] if len(sys.argv) > 5 else "report.txt"

    G = build_graph()
    rows = run_tests(G)
    same_rows = same_pop_rows(G)
    text = report(G, rows, same_rows)
    print(text)
    with open(out_report, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"Saved {out_report}")

    draw_model(G, out_model)
    draw_baseline(G, rows, out_base)
    draw_same_pop(G, same_rows, out_same)
    draw_over(G, rows, out_worst)


if __name__ == "__main__":
    main()
