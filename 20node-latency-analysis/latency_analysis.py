"""
20-node backbone latency analysis — NetworkX model.

Reuses the topology from ../20node-4dc-model (same 20 metros, same 34 x 100G
links, DCs at N1, N4, N16, N20), adds an estimated latency to every link from
its geographic length, and finds, for every data-center pair, the lowest-
latency diverse A and B paths.

ASSUMPTIONS (marked, not given in the request)
  L1. Link length is the base model's route km: great-circle km x 1.3 route
      factor (A1 in the base model).
  L2. Latency is one-way fiber propagation only: 4.9 us per route km (light in
      glass, refractive index ~1.47). Equipment, serialization and queueing
      delay are excluded. RTT = 2 x one-way.
  L3. A and B are node- AND link-disjoint, and neither may pass through a
      third DC (same rule as A3 in the base model).
  L4. "Lowest latency A and B" = the disjoint pair with the lowest combined
      A + B latency (Suurballe, solved exactly as a min-cost flow). Path A is
      the faster path of the pair, B the slower.
  L5. For comparison only, the report also shows the "TE head-end" method:
      A = fastest path, then B = fastest path left once A's links and transit
      nodes are removed. It can give a faster A but a slower (or no) B.
  L6. Fiber floor = straight-line (great-circle) km x 4.9 us, with no route
      factor; stretch = path latency / floor.

Run:  python 20node-latency-analysis/latency_analysis.py
"""
import importlib.util
import itertools
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx

HERE = os.path.dirname(os.path.abspath(__file__))
BASE_PATH = os.path.join(os.path.dirname(HERE), "20node-4dc-model", "backbone_20node_model.py")
_spec = importlib.util.spec_from_file_location("backbone_20node_model", BASE_PATH)
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

US_PER_KM = 4.9              # L2: one-way fiber propagation
DCS = base.DCS
SITES = base.SITES
PATH_A = "#257de0"           # validated categorical slot 1 (blue)
PATH_B = "#f47230"           # validated categorical slot 2 (orange)
BACKBONE = "#b5b5b0"
BLACK = base.BLACK
DC_FILL = base.DC_FILL
LABEL_OFF = dict(base.LABEL_OFF, **{"Dallas": (-2.0, -0.4)})  # clear the N8-N9 latency label
TITLE = "20-Node Backbone: Lowest-Latency Diverse A/B Paths Between Data Centers"


# ---------------------------------------------------------------- model
def build_graph():
    """Base topology plus per-link latency (ms, one-way)."""
    g = base.build_graph()
    for u, v, d in g.edges(data=True):
        km = base.route_km(u, v)
        d["route_km"] = km
        d["ms"] = km * US_PER_KM / 1000
        d["us"] = round(km * US_PER_KM)          # integer weight for min-cost flow
    return g


def path_ms(g, p):
    return sum(g.edges[x, y]["ms"] for x, y in zip(p, p[1:]))


def path_km(g, p):
    return sum(g.edges[x, y]["route_km"] for x, y in zip(p, p[1:]))


def floor_ms(a, b):
    """L6: straight-line fiber latency, no route factor."""
    return base.gc_km(base.METROS[SITES[a]], base.METROS[SITES[b]]) * US_PER_KM / 1000


def disjoint_pair(g, s, t, avoid):
    """L4: node- and link-disjoint pair with lowest A + B latency (Suurballe as
    min-cost flow on a node-split graph). Nodes in `avoid` are not used."""
    h = nx.DiGraph()
    for n in g.nodes:
        if n not in avoid:
            h.add_edge(f"{n}_in", f"{n}_out", capacity=2 if n in (s, t) else 1, weight=0)
    for u, v, d in g.edges(data=True):
        if u in avoid or v in avoid:
            continue
        h.add_edge(f"{u}_out", f"{v}_in", capacity=1, weight=d["us"])
        h.add_edge(f"{v}_out", f"{u}_in", capacity=1, weight=d["us"])
    h.nodes[f"{s}_in"]["demand"] = -2
    h.nodes[f"{t}_out"]["demand"] = 2
    flow = nx.min_cost_flow(h)
    paths = []
    for _ in range(2):
        path, cur = [s], s
        while cur != t:
            for nxt, f in flow[f"{cur}_out"].items():
                if f > 0:
                    flow[f"{cur}_out"][nxt] -= 1
                    cur = nxt[: -len("_in")]
                    path.append(cur)
                    break
        paths.append(path)
    return sorted(paths, key=lambda p: path_ms(g, p))


def sequential_pair(g, s, t, avoid):
    """L5: fastest A, then fastest B with A's links and transit nodes removed."""
    sub = g.subgraph(n for n in g if n not in avoid)
    a = nx.shortest_path(sub, s, t, weight="ms")
    rest = nx.Graph(sub)
    rest.remove_edges_from(zip(a, a[1:]))
    rest.remove_nodes_from(a[1:-1])
    try:
        b = nx.shortest_path(rest, s, t, weight="ms")
    except nx.NetworkXNoPath:
        b = None
    return a, b


def is_diverse(a, b):
    la = {frozenset(e) for e in zip(a, a[1:])}
    lb = {frozenset(e) for e in zip(b, b[1:])}
    return not (set(a[1:-1]) & set(b[1:-1])) and not (la & lb)


def analyze(g):
    rows = []
    for s, t in itertools.combinations(DCS, 2):
        avoid = [x for x in DCS if x not in (s, t)]
        a, b = disjoint_pair(g, s, t, avoid)
        sa, sb = sequential_pair(g, s, t, avoid)
        rows.append(dict(s=s, t=t, a=a, b=b, seq_a=sa, seq_b=sb,
                         a_ms=path_ms(g, a), b_ms=path_ms(g, b),
                         a_km=path_km(g, a), b_km=path_km(g, b),
                         floor=floor_ms(s, t), avoid=avoid))
    return rows


# ---------------------------------------------------------------- report
def fmt_path(p):
    return " - ".join(p)


def report(g, rows):
    out, ok = [TITLE, "=" * len(TITLE), ""], True

    def check(cond, msg):
        nonlocal ok
        ok &= bool(cond)
        out.append(f"  [{'PASS' if cond else 'FAIL'}] {msg}")

    out.append("Assumptions")
    out.append("  L1 link km = great-circle km x 1.3 route factor (base model A1)")
    out.append(f"  L2 one-way latency = {US_PER_KM} us per route km, propagation only; RTT = 2 x one-way")
    out.append("  L3 A and B are node- and link-disjoint and avoid the other two DCs")
    out.append("  L4 pair = lowest combined A + B latency; A is the faster path")
    out.append("  L6 floor = straight-line km x 4.9 us (no route factor)")
    out.append("")

    out.append("Lowest-latency diverse A/B paths per DC pair (one-way ms; RTT = 2x)")
    for r in rows:
        s, t = r["s"], r["t"]
        out.append(f"  {s}-{t}  {SITES[s]} - {SITES[t]}   floor {r['floor']:.2f} ms")
        for tag, p, ms, km in (("A", r["a"], r["a_ms"], r["a_km"]), ("B", r["b"], r["b_ms"], r["b_km"])):
            out.append(f"     {tag}: {ms:6.2f} ms one-way, {2*ms:6.2f} ms RTT, {km:6,.0f} km, "
                       f"{len(p)-1} hops, stretch {ms/r['floor']:.2f}x: {fmt_path(p)}")
        out.append(f"     B - A delta: {r['b_ms']-r['a_ms']:.2f} ms one-way, {2*(r['b_ms']-r['a_ms']):.2f} ms RTT")
        check(is_diverse(r["a"], r["b"]), "A and B share no link and no transit node")
        check(not (set(r["a"] + r["b"]) & set(r["avoid"])), "neither path transits another DC")
        fastest = nx.shortest_path_length(g.subgraph(n for n in g if n not in r["avoid"]),
                                          s, t, weight="ms")
        out.append(f"     fastest single path {fastest:.2f} ms; A is "
                   f"{'the fastest path' if abs(fastest - r['a_ms']) < 1e-9 else f'{r['a_ms']-fastest:.2f} ms slower than it'}")
        sa, sb = r["seq_a"], r["seq_b"]
        if sb is None:
            out.append(f"     TE head-end (A first, then B): A {path_ms(g, sa):.2f} ms {fmt_path(sa)}; "
                       "NO diverse B left")
        elif {tuple(sa), tuple(sb)} == {tuple(r["a"]), tuple(r["b"])}:
            out.append("     TE head-end (A first, then B): same pair")
        else:
            out.append(f"     TE head-end (A first, then B): A {path_ms(g, sa):.2f} ms {fmt_path(sa)}; "
                       f"B {path_ms(g, sb):.2f} ms {fmt_path(sb)}")
        out.append("")

    out.append("Summary table (RTT ms = 2 x one-way; delta = B RTT - A RTT)")
    out.append(f"  {'pair':<8} {'A RTT':>6} {'B RTT':>6} {'RTT delta':>9} {'floor RTT':>9}  A path / B path")
    for r in rows:
        out.append(f"  {r['s']+'-'+r['t']:<8} {2*r['a_ms']:6.1f} {2*r['b_ms']:6.1f} "
                   f"{2*(r['b_ms']-r['a_ms']):9.1f} {2*r['floor']:9.1f}  {fmt_path(r['a'])} / {fmt_path(r['b'])}")
    out.append("")

    out.append("Link latency (one-way)")
    for u, v, d in sorted(g.edges(data=True), key=lambda e: (int(e[0][1:]), int(e[1][1:]))):
        out.append(f"  {u:>3} {SITES[u]:<14} - {v:>3} {SITES[v]:<14} {d['route_km']:>6,.0f} km  {d['ms']:5.2f} ms")
    out.append("")
    out.append("RESULT: " + ("all checks pass" if ok else "CHECK FAILED"))
    return out, ok


def markdown_table(rows):
    """Table used in README.md (RTT, as in te-latency-differential)."""
    lines = ["| DC pair | Path A | A RTT | Path B | B RTT | RTT delta (B − A) | Fiber floor RTT |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        s, t = r["s"], r["t"]
        lines.append(f"| {s}–{t} ({SITES[s]}–{SITES[t]}) | {' → '.join(r['a'])} | "
                     f"{2*r['a_ms']:.1f} ms | {' → '.join(r['b'])} | {2*r['b_ms']:.1f} ms | "
                     f"{2*(r['b_ms']-r['a_ms']):.1f} ms | {2*r['floor']:.1f} ms |")
    return "\n".join(lines)


# ---------------------------------------------------------------- drawing
_RINGS = None


def rings():
    global _RINGS
    if _RINGS is None:
        _RINGS = base.state_outlines()
    return _RINGS


def setup_ax(ax):
    for ring in rings():
        xs, ys = zip(*ring)
        ax.fill(xs, ys, facecolor="#f3f3f0", edgecolor="#d6d6d0", lw=0.5, zorder=0)
    ax.set_xlim(-126, -66)
    ax.set_ylim(23.5, 50)
    ax.set_aspect(1 / math.cos(math.radians(38)))
    ax.axis("off")


def draw_nodes(g, ax, pos, scale=1.0, highlight=(), names=True):
    transit = [n for n in g if n not in DCS]
    nx.draw_networkx_nodes(g, pos, nodelist=transit, node_color="white", edgecolors=BLACK,
                           linewidths=1.2, node_size=430 * scale, ax=ax)
    nx.draw_networkx_nodes(g, pos, nodelist=DCS, node_color=[
        DC_FILL if n in highlight or not highlight else "#9db6e0" for n in DCS],
        node_shape="s", edgecolors=BLACK, linewidths=1.2, node_size=620 * scale, ax=ax)
    fs = 7.5 if scale >= 1 else 5.5
    nx.draw_networkx_labels(g, pos, labels={n: n for n in transit}, font_size=fs, ax=ax)
    nx.draw_networkx_labels(g, pos, labels={n: n for n in DCS}, font_size=fs, font_color="white",
                            font_weight="bold", ax=ax)
    if names:
        for n, (x, y) in pos.items():
            dx, dy = LABEL_OFF.get(SITES[n], (0, -1.25))
            ax.text(x + dx, y + dy, SITES[n] + (" (DC)" if n in DCS else ""), fontsize=7.5,
                    ha="center", va="center", color=DC_FILL if n in DCS else "#555555",
                    fontweight="bold" if n in DCS else "normal", zorder=5,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.75, pad=0.5))


def draw_latency_map(g, path):
    """Topology with one-way latency on every link (all links one line style)."""
    pos = nx.get_node_attributes(g, "pos")
    fig, ax = plt.subplots(figsize=(13, 8))
    setup_ax(ax)
    nx.draw_networkx_edges(g, pos, edge_color=BLACK, width=1.6, ax=ax)
    nx.draw_networkx_edge_labels(
        g, pos, edge_labels={(u, v): f"{d['ms']:.1f}" for u, v, d in g.edges(data=True)},
        font_size=7, font_color="#191919", rotate=False, ax=ax,
        bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="#bbbbbb", lw=0.5))
    draw_nodes(g, ax, pos)
    ax.set_title("20-Node 100G Backbone: Estimated One-Way Link Latency (ms)\n"
                 f"route km (great-circle × 1.3) × {US_PER_KM} µs/km, propagation only",
                 fontsize=12)
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_pair(g, r, ax, small=False):
    pos = nx.get_node_attributes(g, "pos")
    setup_ax(ax)
    nx.draw_networkx_edges(g, pos, edge_color=BACKBONE, width=1.0 if small else 1.4, ax=ax)
    for p, color in ((r["b"], PATH_B), (r["a"], PATH_A)):
        nx.draw_networkx_edges(g, pos, edgelist=list(zip(p, p[1:])), edge_color=color,
                               width=3.2 if small else 4.5, ax=ax)
    draw_nodes(g, ax, pos, scale=0.7 if small else 1.0, highlight=(r["s"], r["t"]), names=not small)
    s, t = r["s"], r["t"]
    ax.set_title(f"{s} {SITES[s]} – {t} {SITES[t]}   RTT delta (B − A) {2*(r['b_ms']-r['a_ms']):.1f} ms",
                 fontsize=10 if small else 12,
                 fontweight="bold")
    # legend in text ink, colored mark beside it
    from matplotlib.lines import Line2D
    handles = [Line2D([0], [0], color=PATH_A, lw=4),
               Line2D([0], [0], color=PATH_B, lw=4)]
    labels = [f"A  {2*r['a_ms']:.1f} ms RTT  {' → '.join(r['a'])}",
              f"B  {2*r['b_ms']:.1f} ms RTT  {' → '.join(r['b'])}"]
    ax.legend(handles, labels, loc="lower left", fontsize=6.5 if small else 9, frameon=True,
              framealpha=0.9, edgecolor="#cccccc", labelcolor="#191919")


def draw_overview(g, rows, path):
    fig, axes = plt.subplots(3, 2, figsize=(15, 15.5))
    for ax, r in zip(axes.flat, rows):
        draw_pair(g, r, ax, small=True)
    fig.suptitle(TITLE + "\nA = faster path (blue), B = slower path (orange); node- and "
                 "link-disjoint, no transit through another DC", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=100, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_single(g, r, path):
    fig, ax = plt.subplots(figsize=(13, 8))
    draw_pair(g, r, ax)
    ax.set_title(f"Diverse lowest-latency paths: {r['s']} {SITES[r['s']]} – {r['t']} "
                 f"{SITES[r['t']]}  (RTT delta B − A = {2*(r['b_ms']-r['a_ms']):.1f} ms)", fontsize=12)
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    g = build_graph()
    rows = analyze(g)
    lines, ok = report(g, rows)
    text = "\n".join(lines)
    print(text)
    print()
    print(markdown_table(rows))
    with open(os.path.join(HERE, "report.txt"), "w") as f:
        f.write(text + "\n")
    draw_latency_map(g, os.path.join(HERE, "latency_map.png"))
    draw_overview(g, rows, os.path.join(HERE, "dc_paths_overview.png"))
    for r in rows:
        draw_single(g, r, os.path.join(HERE, f"dc_paths_{r['s']}_{r['t']}.png"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
