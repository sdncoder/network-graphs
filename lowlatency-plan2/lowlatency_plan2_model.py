"""
Low Latency Prem-to-Cloud Plan2 — NetworkX model (sanitized).

A 11-site backbone with AWS and Internet on-ramps. Sites are anonymized
as A1-A11; positions are schematic, not geographic.
  * dotted "Region 1" and "Region 2" boxes group related sites
  * estimated one-way latency per circuit, each circuit on its own diverse path

Latency per circuit is pre-computed (CIRCUIT_MS) from the real site locations,
which are not published:
    latency_ms = diverse route km x 1.3 route factor x 4.9 us/km / 1000
Circuit 1 on a link takes the direct route; each further circuit takes its
own, progressively longer diverse route. Fiber propagation only: equipment,
queueing and serialization delay are excluded.

Every circuit is its own edge in a MultiGraph and is drawn as a separate
straight line, offset in parallel so circuit diversity is visible.

Run (from the repo root):
    python lowlatency-plan2/lowlatency_plan2_model.py [output.png]

Writes the PNG and report.txt next to this script by default.
"""
import sys
import math
import networkx as nx
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

TITLE = "Low Latency Prem-to-Cloud Plan2"

# ---------------------------------------------------------------------------
# Topology
# ---------------------------------------------------------------------------
SITES = {
    # schematic positions (not geographic)
    "A1":   ((338, 1350), True),
    "A2": ((1026, 432), True),
    "A3": ((1255, 755), False),
    "A4":  ((1404, 162), False),
    "A5":   ((1728, 270), False),
    "A11":  ((700, 1100), False),
    "A6":  ((1000, 1215), False),
    "A7":  ((1215, 1796), True),
    "A8":  ((2376, 446), True),
    "A9":  ((2511, 864), True),
    "A10":  ((2876, 634), False),
}

BACKBONE = [
    ("A2", "A4", 1),
    ("A2", "A5", 1),
    ("A2", "A8", 1),
    ("A2", "A9", 1),
    ("A2", "A3", 2),
    ("A2", "A1", 2),
    ("A2", "A6", 2),
    ("A2", "A11", 2),
    ("A2", "A7", 1),
    ("A3", "A4", 2),
    ("A3", "A5", 2),
    ("A3", "A11", 2),
    ("A3", "A8", 1),
    ("A4", "A11", 1),
    ("A4", "A1", 1),
    ("A5", "A11", 2),
    ("A8", "A10", 1),
    ("A8", "A9", 2),
    ("A9", "A10", 1),
    ("A9", "A11", 1),
    ("A6", "A11", 2),
    ("A11", "A1", 2),
    ("A11", "A7", 1),
    ("A1", "A7", 2),
]

CLOUDS = [
    ("A2", "Internet",          (1026, 81), 2),
    ("A5",   "Internet",          (1998, 162), 2),
    ("A3", "AWS West",          (1498, 932), 2),
    ("A11",  "AWS East",          (600, 1330), 2),
    ("A1",   "AWS West",          (80, 1100), 2),
    ("A7",  "AWS East",          (1566, 1917), 2),
    ("A7",  "Internet",          (864, 1971), 2),
]

# Dotted region boxes: name -> (member sites, padding, label x-fraction,
#                               label edge "top" or "bottom")
REGIONS = {
    "Region 2": (["A8", "A9", "A10"], 70, 0.6, "top"),
    "Region 1": (["A2", "A3"], 60, 0.03, "top"),
}

# ---------------------------------------------------------------------------
# Latency
# ---------------------------------------------------------------------------
# Estimated one-way latency (ms) for each circuit, in circuit order, pre-computed
# from the real site locations (not published): each circuit's own diverse
# route x ROUTE_FACTOR x FIBER_US_PER_KM. AWS circuits run to the assumed region
# (AWS East = us-east-1, AWS West = us-west-2). Internet hand-offs are local.
ROUTE_FACTOR = 1.3        # fiber route vs. geometric path (slack, rights-of-way)
FIBER_US_PER_KM = 4.9     # light in single-mode fiber (n ~ 1.468)

CIRCUIT_MS = {
    ("A2", "A4"): [0.054],
    ("A2", "A5"): [0.385],
    ("A2", "A8"): [35.538],
    ("A2", "A9"): [35.331],
    ("A2", "A3"): [0.089, 0.098],
    ("A2", "A1"): [25.086, 25.921],
    ("A2", "A6"): [2.073, 2.145],
    ("A2", "A11"): [2.244, 2.322],
    ("A2", "A7"): [11.252],
    ("A3", "A4"): [0.129, 0.135],
    ("A3", "A5"): [0.47, 0.486],
    ("A3", "A11"): [2.161, 2.236],
    ("A3", "A8"): [35.624],
    ("A4", "A11"): [2.289],
    ("A4", "A1"): [25.14],
    ("A5", "A11"): [2.629, 2.72],
    ("A8", "A10"): [0.132],
    ("A8", "A9"): [0.301, 0.311],
    ("A9", "A10"): [0.194],
    ("A9", "A11"): [37.568],
    ("A6", "A11"): [0.284, 0.294],
    ("A11", "A1"): [23.333, 24.113],
    ("A11", "A7"): [9.508],
    ("A1", "A7"): [23.905, 24.703],
    ("A3", "AWS West"): [23.424, 24.207],
    ("A11", "AWS East"): [0.029, 0.05],
    ("A1", "AWS West"): [8.345, 8.633],
    ("A7", "AWS East"): [9.537, 9.865],
}


def circuit_paths():
    """One record per circuit (backbone + AWS)."""
    rows = []
    for (a, z), ms_list in CIRCUIT_MS.items():
        kind = "cloud" if z.startswith("AWS") else "backbone"
        b = f"{a}:{z}" if kind == "cloud" else z
        for k, ms in enumerate(ms_list):
            rows.append(dict(a=a, b=b, z=z, kind=kind, circuit=k + 1,
                             of=len(ms_list), ms=ms))
    return rows


def link_latency():
    """(a, b) -> (min_ms, max_ms) across that link's circuits."""
    out = {}
    for r in circuit_paths():
        lo, hi = out.get((r["a"], r["b"]), (1e9, 0))
        out[(r["a"], r["b"])] = (min(lo, r["ms"]), max(hi, r["ms"]))
    return out


def fmt_ms(x):
    return f"{x:.2f}" if x < 1 else f"{x:.1f}"


def link_label(a, b, n, lat=None):
    lat = link_latency() if lat is None else lat
    key = (a, b) if (a, b) in lat else (b, a)
    if key not in lat:
        return str(n)
    lo, hi = lat[key]
    span = fmt_ms(lo) if fmt_ms(lo) == fmt_ms(hi) else f"{fmt_ms(lo)}–{fmt_ms(hi)}"
    return f"{n} | {span} ms"


# ---------------------------------------------------------------------------
# Drawing constants
# ---------------------------------------------------------------------------
CGX_BADGE = {"A7": (0.35, 1.25), "A1": (0.0, 1.4)}
LABEL_T = {("A4", "A1"): 0.75, ("A2", "A6"): 0.7, ("A2", "A5"): 0.62,
           ("A2", "A2:Internet"): 0.72}
SITE_R = 52
CIRCUIT_GAP = 11
CLOUD_W, CLOUD_H = 128, 70
BLACK = "#1a1a1a"
UNITS_PER_INCH = 92   # drawing units per inch: keeps sites, labels and fonts the same size


def build_graph():
    g = nx.MultiGraph()
    for name, (pos, cgx) in SITES.items():
        g.add_node(name, kind="site", pos=pos, cgx=cgx)
    for a, b, n in BACKBONE:
        for i in range(n):
            g.add_edge(a, b, kind="backbone", circuit=i + 1, of=n)
    for site, cloud, pos, n in CLOUDS:
        cid = f"{site}:{cloud.replace(chr(10), ' ')}"
        g.add_node(cid, kind="cloud", pos=pos, label=cloud,
                   internet=cloud == "Internet")
        for i in range(n):
            g.add_edge(site, cid, kind="external", circuit=i + 1, of=n)
    return g


def region_box(members, pad):
    """(x0, y0, x1, y1) enclosing the member sites and their CGX badges."""
    xs, ys = [], []
    for s in members:
        (x, y), cgx = SITES[s]
        xs += [x - SITE_R, x + SITE_R]
        ys += [y - SITE_R, y + SITE_R]
        if cgx:
            bx, by = CGX_BADGE.get(s, (0.9, -0.95))
            cx, cy = x + SITE_R * bx, y + SITE_R * by
            xs += [cx - 30, cx + 30]
            ys += [cy - 18, cy + 18]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def offsets(n):
    return [(i - (n - 1) / 2) * CIRCUIT_GAP for i in range(n)]


def seg_point_dist(p, a, b):
    ax, ay = a; bx, by = b; px, py = p
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def check_visibility(g):
    """Every line must clear every node it doesn't terminate on, and no
    node outside a region may sit inside its box."""
    pos = nx.get_node_attributes(g, "pos")
    problems = []
    for a, b in {tuple(sorted(e)) for e in g.edges()}:
        for n, p in pos.items():
            if n in (a, b):
                continue
            clear = SITE_R if g.nodes[n]["kind"] == "site" else CLOUD_H / 2
            d = seg_point_dist(p, pos[a], pos[b])
            if d < clear + 2 * CIRCUIT_GAP:
                problems.append((a, b, n, round(d)))
    for name, (members, pad, *_) in REGIONS.items():
        x0, y0, x1, y1 = region_box(members, pad)
        for n, (x, y) in pos.items():
            if n not in members and x0 - 60 < x < x1 + 60 and y0 - 40 < y < y1 + 40:
                problems.append((name, "contains", n))
    return problems


def _seg_rect(p, q, r):
    """Does segment p-q cross rectangle r = (x0, y0, x1, y1)? (Liang-Barsky)"""
    (x1, y1), (x2, y2) = p, q
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for pv, qv in ((-dx, x1 - r[0]), (dx, r[2] - x1), (-dy, y1 - r[1]), (dy, r[3] - y1)):
        if pv == 0:
            if qv < 0:
                return False
            continue
        t = qv / pv
        if pv < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def label_size(txt):
    if txt.isdigit():
        return 26, 30
    return 7.6 * len(txt) + 14, 26


def place_labels(g):
    """(a, b) -> (x, y, text): put each count/latency label where it crosses
    the fewest other lines, nodes, badges and already-placed labels."""
    pos = nx.get_node_attributes(g, "pos")
    lat = link_latency()
    links = {}
    for a, b, d in g.edges(data=True):
        links.setdefault((a, b), d)
    segs = [((a, b), pos[a], pos[b]) for a, b in links]
    for members, pad, *_ in REGIONS.values():
        x0, y0, x1, y1 = region_box(members, pad)
        for p, q in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
                     ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            segs.append((None, p, q))
    blocks = []
    for n, d in g.nodes(data=True):
        x, y = pos[n]
        if d["kind"] == "site":
            blocks.append((x - SITE_R, y - SITE_R, x + SITE_R, y + SITE_R))
            if d["cgx"]:
                bx, by = CGX_BADGE.get(n, (0.9, -0.95))
                cx, cy = x + SITE_R * bx, y + SITE_R * by
                blocks.append((cx - 30, cy - 18, cx + 30, cy + 18))
        else:
            blocks.append((x - CLOUD_W / 2, y - CLOUD_H / 2, x + CLOUD_W / 2, y + CLOUD_H / 2))
    for name, (members, pad, lt, edge) in REGIONS.items():
        x0, y0, x1, y1 = region_box(members, pad)
        lx, ly = x0 + (x1 - x0) * lt, (y0 if edge == "top" else y1)
        blocks.append((lx - 70, ly - 18, lx + 70, ly + 18))

    def overlap(r, o):
        return r[0] < o[2] and o[0] < r[2] and r[1] < o[3] and o[1] < r[3]

    order = sorted(links, key=lambda k: -len(link_label(*k, links[k]["of"], lat)))
    placed = {}
    for a, b in order:
        n = links[(a, b)]["of"]
        txt = link_label(a, b, n, lat)
        w, h = label_size(txt)
        (x1, y1), (x2, y2) = pos[a], pos[b]
        best = None
        pref = LABEL_T.get((a, b), 0.5 if links[(a, b)]["kind"] == "backbone" else 0.55)
        for i in range(0, 61):
            t = 0.2 + i * 0.01
            lx, ly = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            r = (lx - w / 2 - 4, ly - h / 2 - 4, lx + w / 2 + 4, ly + h / 2 + 4)
            cost = abs(t - pref) * 2
            cost += sum(100 for o in blocks if overlap(r, o))
            cost += sum(10 for k, p, q in segs if k != (a, b) and _seg_rect(p, q, r))
            if cost < (best[0] if best else 1e9):
                best = (cost, lx, ly, r)
        _, lx, ly, r = best
        blocks.append(r)
        placed[(a, b)] = (lx, ly, txt)
    return placed


def draw(g, out):
    pos = nx.get_node_attributes(g, "pos")
    pos0 = list(pos.values())
    span_x = max(p[0] for p in pos0) - min(p[0] for p in pos0) + 220
    span_y = max(p[1] for p in pos0) - min(p[1] for p in pos0) + 220
    fig, ax = plt.subplots(figsize=(span_x / UNITS_PER_INCH, span_y / UNITS_PER_INCH))
    ax.set_aspect("equal")
    ax.axis("off")

    # region boxes (behind everything)
    for name, (members, pad, lt, edge) in REGIONS.items():
        x0, y0, x1, y1 = region_box(members, pad)
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False,
                               ec=BLACK, lw=2.5, ls=(0, (2, 3)), zorder=0))
        ax.text(x0 + (x1 - x0) * lt, y0 if edge == "top" else y1, name, ha="center", va="center",
                fontsize=18, fontweight="bold", zorder=6,
                bbox=dict(boxstyle="square,pad=0.25", fc="white", ec="none"))

    links = {}
    for a, b, d in g.edges(data=True):
        links.setdefault((a, b), d)
    labels = place_labels(g)

    for (a, b), d in links.items():
        n = d["of"]
        (x1, y1), (x2, y2) = pos[a], pos[b]
        L = math.hypot(x2 - x1, y2 - y1)
        nx_, ny_ = -(y2 - y1) / L, (x2 - x1) / L
        for off in offsets(n):
            ax.plot([x1 + nx_ * off, x2 + nx_ * off],
                    [y1 + ny_ * off, y2 + ny_ * off],
                    color=BLACK, lw=2.0, solid_capstyle="butt", zorder=1)
        lx, ly, txt = labels[(a, b)]
        ax.text(lx, ly, txt, ha="center", va="center",
                fontsize=14 if txt.isdigit() else 11,
                fontweight="bold", color=BLACK, zorder=3,
                bbox=dict(boxstyle="round,pad=0.2", fc="white",
                          ec=BLACK, lw=1.2))

    for n, d in g.nodes(data=True):
        x, y = pos[n]
        if d["kind"] == "site":
            ax.add_patch(Circle((x, y), SITE_R, fc="white", ec=BLACK,
                                lw=3.5, zorder=4))
            ax.text(x, y, n, ha="center", va="center",
                    fontsize=17 if len(n) <= 4 else 14,
                    fontweight="bold", zorder=5)
            if d["cgx"]:
                bx, by = CGX_BADGE.get(n, (0.9, -0.95))
                ax.text(x + SITE_R * bx, y + SITE_R * by, "CGX",
                        ha="center", va="center", fontsize=13, zorder=6,
                        bbox=dict(boxstyle="round,pad=0.3", fc="white",
                                  ec=BLACK, lw=2))
        else:
            ax.add_patch(FancyBboxPatch(
                (x - CLOUD_W / 2, y - CLOUD_H / 2), CLOUD_W, CLOUD_H,
                boxstyle="round,pad=0,rounding_size=30",
                fc="white", ec=BLACK, lw=2.2, zorder=4))
            ax.text(x, y, d["label"], ha="center", va="center",
                    fontsize=12.5, zorder=5)

    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    for members, pad, *_ in REGIONS.values():
        x0, y0, x1, y1 = region_box(members, pad)
        xs += [x0, x1]; ys += [y0, y1]
    ax.set_xlim(min(xs) - 110, max(xs) + 110)
    ax.set_ylim(max(ys) + 110, min(ys) - 110)
    ax.set_title(TITLE, fontsize=20, pad=12)
    fig.savefig(out, dpi=110, bbox_inches="tight", facecolor="white")


def report(g):
    sites = [n for n, d in g.nodes(data=True) if d["kind"] == "site"]
    bb = g.subgraph(sites)
    print(TITLE)
    print(f"Sites: {len(sites)}   Clouds: {g.number_of_nodes() - len(sites)}")
    print(f"Backbone links: {len(BACKBONE)}   circuits: {bb.number_of_edges()}")
    ext = sum(n for *_, n in CLOUDS)
    print(f"Cloud/Internet links: {len(CLOUDS)}   circuits: {ext}")
    print(f"Total circuits: {g.number_of_edges()}")
    for name, (members, *_ ) in REGIONS.items():
        print(f"{name}: {', '.join(members)}")

    simple = nx.Graph(bb)
    print("\nBackbone circuits per site:")
    for s in sorted(sites, key=lambda s: -bb.degree(s)):
        print(f"  {s:5} {bb.degree(s):2} circuits to {simple.degree(s)} sites")
    aps = list(nx.articulation_points(simple))
    print(f"\nBackbone articulation points: {aps or 'none'}")
    print(f"Min site cut (node connectivity): {nx.node_connectivity(simple)}")
    print(f"Min link cut (edge connectivity): {nx.edge_connectivity(simple)}")
    single = [f"{a}-{b}" for a, b, n in BACKBONE if n == 1]
    print(f"Single-circuit links: {', '.join(single)}")

    print("\nEstimated one-way latency (each circuit on its own diverse path)")
    print(f"  {'Link':16} {'Ckts':>4} {'One-way ms':>14}")
    by_link = {}
    for r in circuit_paths():
        by_link.setdefault((r["a"], r["z"]), []).append(r)
    for (a, z), rs in sorted(by_link.items(), key=lambda kv: kv[1][0]["ms"]):
        ms = [r["ms"] for r in rs]
        msr = fmt_ms(min(ms)) if len(rs) == 1 else f"{fmt_ms(min(ms))}-{fmt_ms(max(ms))}"
        print(f"  {a + '-' + z:16} {len(rs):>4} {msr:>14}")


if __name__ == "__main__":
    import io
    import os
    from contextlib import redirect_stdout
    out_dir = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(out_dir, exist_ok=True)
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(out_dir, "lowlatency_plan2_model.png")
    G = build_graph()
    buf = io.StringIO()
    with redirect_stdout(buf):
        report(G)
        bad = check_visibility(G)
        print("\nLine visibility:", "all clear" if not bad else bad)
    print(buf.getvalue(), end="")
    with open(os.path.join(out_dir, "report.txt"), "w") as f:
        f.write(buf.getvalue())
    draw(G, out)
    print(f"\nWrote {out}")
