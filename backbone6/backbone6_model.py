"""
Backbone6 network model (NetworkX), sanitized

A 13-site backbone core with two AWS cloud on-ramps. Sites are anonymized as
A1-A13, numbered west to east (then north to south) across the schematic.

  - AWS East homed to A13 and A12
  - AWS West homed to A3 and A2

Each link carries an estimated one-way latency, pre-computed from the real
site locations (not published) with:

    latency_ms = great_circle_km * ROUTE_FACTOR * FIBER_US_PER_KM / 1000

  - ROUTE_FACTOR   : fiber path is longer than the straight line (1.3)
  - FIBER_US_PER_KM: light in single-mode fiber, ~4.9 us/km (n ~= 1.468)
  - Propagation only: excludes equipment, queueing and serialization delay
  - AWS links are measured to an assumed region: AWS East = us-east-1,
    AWS West = us-west-2

Outputs
  1. backbone6_model.png           - the topology with latency on every link
  2. backbone6_ab_differential.png - the site with the largest latency
     differential between its two diverse A/B paths to AWS East
     (no link/node failure)

A/B paths: for each site, the lowest-total-latency pair of paths to AWS East
that share no links, no transit sites and no AWS on-ramp (min-cost flow on a
node-split graph). Path A is the faster of the two, Path B the slower;
differential = B - A.

Usage
  pip install networkx matplotlib
  python backbone6_model.py [model.png] [ab_differential.png]
"""

import sys

import matplotlib.pyplot as plt
import networkx as nx
from matplotlib.lines import Line2D
from matplotlib.patches import Circle

ROUTE_FACTOR = 1.3
FIBER_US_PER_KM = 4.9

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


def diverse_pair(G, src, dst):
    """Lowest-total-latency pair of paths src -> dst sharing no links or
    intermediate nodes (Suurballe via min-cost flow on a node-split graph)."""
    D = nx.DiGraph()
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

    D.nodes[src]["demand"] = -2
    D.nodes[dst]["demand"] = 2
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

    def cost(p):
        return sum(G.edges[a, b]["latency_ms"] for a, b in zip(p, p[1:]))

    paths.sort(key=cost)
    return (paths[0], cost(paths[0])), (paths[1], cost(paths[1]))


def largest_differential(G, cloud="AWS East"):
    best = None
    for s in SITE_POS:
        pair = diverse_pair(G, s, cloud)
        if pair is None:
            continue
        (pa, ca), (pb, cb) = pair
        if best is None or cb - ca > best[0]:
            best = (cb - ca, s, pa, ca, pb, cb)
    return best

# ---------------------------------------------------------------- drawing


CLOUD_FILL, CLOUD_EDGE, CLOUD_LINK = "#e6e6e6", "#7a7a7a", "#2f6fb5"
DARK, GREY = "#1f1f1f", "#c4c4c4"
PATH_A, PATH_B = "#d62728", "#1f5fbf"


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


def edge_label(ax, pos, u, v, ms, color):
    t = LABEL_POS.get((u, v))
    if t is None:
        t = LABEL_POS.get((v, u))
        t = 0.5 if t is None else 1 - t
    x = pos[u][0] + (pos[v][0] - pos[u][0]) * t
    y = pos[u][1] + (pos[v][1] - pos[u][1]) * t
    ax.text(x, y, fmt_ms(ms), fontsize=8.5, color=color, ha="center",
            va="center", zorder=5,
            bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=color, lw=0.6))


def site_labels(ax, pos, nodes, color=DARK):
    for n in nodes:
        x, y = pos[n]
        ax.text(x, y, n, ha="center", va="center", fontsize=8,
                fontweight="bold", color=color, zorder=6)


def footer():
    return (f"Latency = great-circle distance × {ROUTE_FACTOR} route factor × "
            f"{FIBER_US_PER_KM} µs/km fiber propagation, excludes equipment "
            "and queueing delay.   AWS East (us-east-1) homed to "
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

    ax.set_title("Backbone6 — 13-site backbone + AWS East / West "
                 "(estimated one-way latency)", fontsize=15, pad=14)
    fig.text(0.5, 0.02, footer(), ha="center", fontsize=9.5, color="#555555")
    ax.axis("off")
    ax.margins(0.05)
    plt.tight_layout(rect=(0, 0.04, 1, 1))
    plt.savefig(out, dpi=200, facecolor="white")
    plt.close(fig)
    print(f"Saved {out}")


def draw_differential(G, best, out, cloud="AWS East"):
    diff, s, pa, ca, pb, cb = best
    pos = pos_all()
    sites = [n for n, d in G.nodes(data=True) if d["role"] == "site"]
    ea = list(zip(pa, pa[1:]))
    eb = list(zip(pb, pb[1:]))
    on_path = set(pa) | set(pb)

    fig, ax = plt.subplots(figsize=(18, 11))
    ax.set_aspect("equal")
    nx.draw_networkx_edges(G, pos, ax=ax, edge_color=GREY, width=1.6)
    nx.draw_networkx_edges(G, pos, edgelist=ea, ax=ax, edge_color=PATH_A,
                           width=5)
    nx.draw_networkx_edges(G, pos, edgelist=eb, ax=ax, edge_color=PATH_B,
                           width=5)
    off = [n for n in sites if n not in on_path]
    on = [n for n in sites if n in on_path]
    nx.draw_networkx_nodes(G, pos, nodelist=off, ax=ax, node_size=620,
                           node_color="white", edgecolors=GREY, linewidths=2)
    nx.draw_networkx_nodes(G, pos, nodelist=on, ax=ax, node_size=820,
                           node_color="white", edgecolors=DARK, linewidths=2.8)
    site_labels(ax, pos, off, color="#9a9a9a")
    site_labels(ax, pos, on)
    for c in CLOUDS:
        draw_cloud(ax, pos[c], c)
    for (u, v) in ea:
        edge_label(ax, pos, u, v, G.edges[u, v]["latency_ms"], PATH_A)
    for (u, v) in eb:
        edge_label(ax, pos, u, v, G.edges[u, v]["latency_ms"], PATH_B)

    ax.legend(handles=[Line2D([], [], color=PATH_A, lw=4, label="Path A"),
                       Line2D([], [], color=PATH_B, lw=4, label="Path B")],
              loc="upper right")
    box = (f"Path A  {ca:.1f} ms   {' → '.join(pa)}\n"
           f"Path B  {cb:.1f} ms   {' → '.join(pb)}\n"
           f"Differential  {diff:.1f} ms")
    ax.text(0.01, 0.06, box, transform=ax.transAxes, family="monospace",
            fontsize=10, va="bottom",
            bbox=dict(boxstyle="round,pad=0.5", fc="white", ec="#777777"))
    ax.set_title(f"Backbone6 — largest A/B latency differential to {cloud}, "
                 f"no link/node failure: {s} ({diff:.1f} ms)",
                 fontsize=14, pad=14)
    fig.text(0.5, 0.02,
             "Diverse = no shared links, transit sites or AWS on-ramp. "
             f"Latency = great-circle km × {ROUTE_FACTOR} × "
             f"{FIBER_US_PER_KM} µs/km; AWS East assumed us-east-1. "
             "Excludes equipment delay.",
             ha="center", fontsize=9.5, color="#555555")
    ax.axis("off")
    ax.margins(0.05)
    plt.tight_layout(rect=(0, 0.04, 1, 1))
    plt.savefig(out, dpi=200, facecolor="white")
    plt.close(fig)
    print(f"Saved {out}")

# ---------------------------------------------------------------- main


def main():
    out_model = sys.argv[1] if len(sys.argv) > 1 else "backbone6_model.png"
    out_diff = sys.argv[2] if len(sys.argv) > 2 else "backbone6_ab_differential.png"

    G = build_graph()
    print(f"Sites: {len(SITE_POS)}   Clouds: {len(CLOUDS)}")
    print(f"Backbone links: {len(LINKS)}   "
          f"AWS links: {sum(len(h) for h in CLOUDS.values())}")
    print(f"Connected: {nx.is_connected(G)}")

    print("\nBackbone link latency (one-way, estimated)")
    for a, z, ms in sorted(LINKS, key=lambda r: -r[2]):
        print(f"  {a:>3} - {z:<3} {ms:6.2f} ms")
    print("\nAWS link latency (one-way, estimated, to assumed region)")
    for cloud, hubs in CLOUDS.items():
        for hub, ms in hubs.items():
            print(f"  {cloud} - {hub:<3} {ms:6.2f} ms")

    print("\nDiverse A/B paths to AWS East (no failure)")
    for s in SITE_POS:
        pair = diverse_pair(G, s, "AWS East")
        if pair:
            (pa, ca), (pb, cb) = pair
            print(f"  {s:>3}  A {ca:5.1f} ms  B {cb:5.1f} ms  "
                  f"diff {cb - ca:5.1f} ms")
    best = largest_differential(G)
    print(f"\nLargest differential: {best[1]} ({best[0]:.1f} ms)")

    draw_model(G, out_model)
    draw_differential(G, best, out_diff)


if __name__ == "__main__":
    main()
