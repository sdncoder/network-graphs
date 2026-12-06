"""
20-node 100G backbone with four data centers — NetworkX model.

Requirements (project instructions):
  1. 20-node backbone, N1..N20
  2. every link is 100G
  3. data centers (DCs) at N1, N4, N16, N20
  4. DCs as diverse from each other as possible
  5. every DC has exactly 4 links
  6. at least 2 diverse paths between every DC pair

Design idea
  * Each DC homes onto its own 4 transit nodes ("home nodes"). The 4 home sets
    are disjoint and together cover all 16 transit nodes, so no transit node
    touches two DCs and no DC links straight to another DC. This is the most
    DC-to-DC separation a 20-node, degree-4 design allows: every DC pair is
    at least 3 hops apart and no single transit node sits next to two DCs.
  * Each home node has exactly one link into each of the other three
    clusters. That gives every DC pair 4 node-disjoint 3-hop paths (as many as
    a 4-link DC can have) that avoid the other DCs, with every transit node at
    degree 4. Which node pairs up with which is optimized for the shortest
    total link length (see _cluster_matching).

ASSUMPTIONS (marked, not given in the requirements)
  A1. Positions are schematic, not geographic. "Diverse" is measured in
      topology terms: shared nodes, shared links and hop distance.
  A2. "Diverse paths" means node- AND link-disjoint (no common transit node or
      link). DC-to-DC paths may not transit a third DC.
  A3. One 100G circuit per link; no parallel circuits. Link cost = 1 hop.
  A4. Transit nodes are capped at 4 links, like the DCs, so no transit node
      carries more paths than a DC.

Run:  python backbone-20node-dc/backbone_20node_model.py
"""
import itertools
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = "20-Node 100G Backbone, Data Centers at N1, N4, N16, N20"
LINK_GBPS = 100

DCS = ["N1", "N4", "N16", "N20"]

# DC -> its 4 home transit nodes, ordered from the horizontal (top/bottom)
# edge round to the vertical (left/right) edge of the drawing.
HOME = {
    "N1":  ["N2", "N3", "N5", "N6"],      # top-left
    "N4":  ["N7", "N8", "N9", "N10"],     # top-right
    "N16": ["N11", "N12", "N13", "N14"],  # bottom-left
    "N20": ["N15", "N17", "N18", "N19"],  # bottom-right
}

CORNER = {"N1": (0, 10), "N4": (14, 10), "N16": (0, 0), "N20": (14, 0)}


def _positions():
    """Schematic layout (A1): DCs in the corners, home nodes on an arc
    around their DC, facing into the drawing."""
    pos = dict(CORNER)
    for dc, homes in HOME.items():
        cx, cy = CORNER[dc]
        sx = 1 if cx == 0 else -1          # point into the drawing
        sy = 1 if cy == 0 else -1
        for i, h in enumerate(homes):
            ang = math.radians(90 * i / 3)  # 0 deg = along the horizontal edge
            pos[h] = (cx + sx * 3.2 * math.cos(ang), cy + sy * 3.2 * math.sin(ang))
    return pos


def _cluster_matching(pos, a, b):
    """Optimization step: choose which home node of cluster `a` links to which
    home node of cluster `b`. Every one of the 4! = 24 one-to-one matchings
    gives 4 node-disjoint 3-hop paths between the two DCs, so pick the one with
    the shortest total (schematic) link length, then the fewest crossings."""
    def length(u, v):
        return math.dist(pos[u], pos[v])

    def crossings(pairs):
        def ccw(p, q, r):
            return (r[1] - p[1]) * (q[0] - p[0]) > (q[1] - p[1]) * (r[0] - p[0])
        n = 0
        for (u1, v1), (u2, v2) in itertools.combinations(pairs, 2):
            p1, p2, p3, p4 = pos[u1], pos[v1], pos[u2], pos[v2]
            if ccw(p1, p3, p4) != ccw(p2, p3, p4) and ccw(p1, p2, p3) != ccw(p1, p2, p4):
                n += 1
        return n

    best = min(itertools.permutations(HOME[b]),
               key=lambda perm: (round(sum(length(u, v) for u, v in zip(HOME[a], perm)), 6),
                                 crossings(list(zip(HOME[a], perm)))))
    return list(zip(HOME[a], best))


def _links(pos):
    links = []
    # DC access: 4 links per DC, one to each home node
    for dc, homes in HOME.items():
        links += [(dc, h) for h in homes]
    # inter-cluster: each home node gets exactly one link into each of the
    # other three clusters (4 links per cluster pair, 24 in all)
    for a, b in itertools.combinations(DCS, 2):
        links += _cluster_matching(pos, a, b)
    return links


def build_graph():
    g = nx.Graph()
    pos = _positions()
    links = _links(pos)
    for n in sorted(pos, key=lambda s: int(s[1:])):
        g.add_node(n, dc=n in DCS, pos=pos[n])
    for u, v in links:
        assert not g.has_edge(u, v), f"duplicate link {u}-{v}"
        g.add_edge(u, v, capacity_gbps=LINK_GBPS, cost=1)
    return g


# ---------------------------------------------------------------- analysis
def shortest_disjoint_pair(g, s, t, avoid=()):
    """Shortest pair of node- and link-disjoint paths (Suurballe via min-cost
    flow on a node-split graph). `avoid` nodes may not be used as transit."""
    h = nx.DiGraph()
    for n in g.nodes:
        if n in avoid:
            continue
        h.add_edge(f"{n}_in", f"{n}_out", capacity=2 if n in (s, t) else 1, weight=0)
    for u, v, d in g.edges(data=True):
        if u in avoid or v in avoid:
            continue
        h.add_edge(f"{u}_out", f"{v}_in", capacity=1, weight=d["cost"])
        h.add_edge(f"{v}_out", f"{u}_in", capacity=1, weight=d["cost"])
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
    return sorted(paths, key=len)


def verify(g):
    """Check every requirement; return (lines, all_ok)."""
    out, ok = [], True

    def check(cond, msg):
        nonlocal ok
        ok &= bool(cond)
        out.append(f"  [{'PASS' if cond else 'FAIL'}] {msg}")

    out.append("Requirement checks")
    check(sorted(g.nodes, key=lambda s: int(s[1:])) == [f"N{i}" for i in range(1, 21)],
          "R1  20 nodes, N1..N20")
    check(all(d["capacity_gbps"] == 100 for *_, d in g.edges(data=True)),
          f"R2  all {g.number_of_edges()} links are 100G")
    check(all(g.nodes[n]["dc"] for n in DCS) and sum(d["dc"] for _, d in g.nodes(data=True)) == 4,
          "R3  data centers at N1, N4, N16, N20")
    check(all(g.degree(n) == 4 for n in DCS),
          "R5  every DC has exactly 4 links (" +
          ", ".join(f"{n}={g.degree(n)}" for n in DCS) + ")")

    # R4: diversity between DCs
    no_dc_dc = all(not g.has_edge(a, b) for a, b in itertools.combinations(DCS, 2))
    nbr = {n: set(g.neighbors(n)) for n in DCS}
    no_shared = all(not (nbr[a] & nbr[b]) for a, b in itertools.combinations(DCS, 2))
    hops = {(a, b): nx.shortest_path_length(g, a, b) for a, b in itertools.combinations(DCS, 2)}
    check(no_dc_dc, "R4a no direct DC-to-DC link")
    check(no_shared, "R4b no transit node is adjacent to two DCs (disjoint home sets)")
    check(min(hops.values()) >= 3,
          f"R4c every DC pair is >= 3 hops apart (min {min(hops.values())}, the maximum "
          "possible when 4 DCs x 4 links use all 16 transit nodes)")

    # R6: diverse paths between every DC pair, not transiting another DC
    out.append("")
    out.append("R6  Diverse paths between DC pairs (other DCs excluded as transit)")
    for a, b in itertools.combinations(DCS, 2):
        others = [x for x in DCS if x not in (a, b)]
        sub = g.subgraph(n for n in g if n not in others)
        k_node = nx.node_connectivity(sub, a, b)
        k_edge = nx.edge_connectivity(sub, a, b)
        p1, p2 = shortest_disjoint_pair(g, a, b, avoid=others)
        disjoint = not (set(p1[1:-1]) & set(p2[1:-1]))
        check(k_node >= 2 and disjoint,
              f"{a:>3}-{b:<3} node-disjoint paths={k_node}, link-disjoint={k_edge}, "
              f"min hops={hops[(a, b)]}")
        out.append(f"         primary   ({len(p1)-1} hops): {' - '.join(p1)}")
        out.append(f"         secondary ({len(p2)-1} hops): {' - '.join(p2)}")

    # Survivability: any single node or link failure
    out.append("")
    out.append("Survivability")
    worst_link = all(
        all(nx.has_path(nx.restricted_view(g, [], [e]), a, b)
            for a, b in itertools.combinations(DCS, 2))
        for e in g.edges)
    check(worst_link, "every DC pair stays connected after any single link failure")
    transit = [n for n in g if n not in DCS]
    worst_node = all(
        nx.has_path(nx.restricted_view(g, [x], []), a, b)
        for x in transit for a, b in itertools.combinations(DCS, 2))
    check(worst_node, "every DC pair stays connected after any single transit node failure")
    double = all(
        nx.has_path(nx.restricted_view(g, [], list(es)), a, b)
        for es in itertools.combinations(g.edges, 2)
        for a, b in itertools.combinations(DCS, 2))
    check(double, "every DC pair stays connected after any two simultaneous link failures")
    check(nx.node_connectivity(g) >= 2, f"whole backbone is {nx.node_connectivity(g)}-node-connected")

    out.append("")
    out.append("Summary")
    out.append(f"  nodes {g.number_of_nodes()}, links {g.number_of_edges()} x 100G, "
               f"total {g.number_of_edges() * LINK_GBPS / 1000:.1f} Tb/s of link capacity")
    degs = sorted({g.degree(n) for n in transit})
    check(max(degs) <= 4, f"A4  transit node degree {degs} (cap 4)")
    for dc in DCS:
        out.append(f"  {dc:>3} home nodes: {', '.join(HOME[dc])}")
    out.append(f"  diameter {nx.diameter(g)} hops, avg shortest path "
               f"{nx.average_shortest_path_length(g):.2f} hops")
    return out, ok


# ---------------------------------------------------------------- drawing
DC_FILL = "#2a6fdb"
BLACK = "#1a1a1a"


def draw(g, path):
    pos = nx.get_node_attributes(g, "pos")
    fig, ax = plt.subplots(figsize=(11, 8.4))
    access = [(u, v) for u, v in g.edges if u in DCS or v in DCS]
    owner = {h: dc for dc, hs in HOME.items() for h in hs}
    diagonal = [(u, v) for u, v in g.edges if (u, v) not in access
                and {owner[u], owner[v]} in ({"N1", "N20"}, {"N4", "N16"})]
    inter = [e for e in g.edges if e not in access and e not in diagonal]
    nx.draw_networkx_edges(g, pos, edgelist=access, edge_color=DC_FILL, width=2.4, ax=ax)
    nx.draw_networkx_edges(g, pos, edgelist=diagonal, edge_color="#999999", width=1.4, style="dashed", ax=ax)
    nx.draw_networkx_edges(g, pos, edgelist=inter, edge_color=BLACK, width=1.8, ax=ax)
    transit = [n for n in g if n not in DCS]
    nx.draw_networkx_nodes(g, pos, nodelist=transit, node_color="white",
                           edgecolors=BLACK, linewidths=1.6, node_size=900, ax=ax)
    nx.draw_networkx_nodes(g, pos, nodelist=DCS, node_color=DC_FILL, node_shape="s",
                           edgecolors=BLACK, linewidths=1.6, node_size=1500, ax=ax)
    nx.draw_networkx_labels(g, pos, labels={n: n for n in transit}, font_size=10, ax=ax)
    nx.draw_networkx_labels(g, pos, labels={n: f"{n}\nDC" for n in DCS},
                            font_size=10, font_color="white", font_weight="bold", ax=ax)
    from matplotlib.lines import Line2D
    ax.legend(handles=[
        Line2D([], [], color=DC_FILL, lw=2.4, label="DC access link (4 per DC)"),
        Line2D([], [], color=BLACK, lw=1.8, label="Link to a neighboring cluster"),
        Line2D([], [], color="#999999", lw=1.4, ls="--", label="Diagonal link (N1-N20, N4-N16 clusters)"),
    ], loc="center", frameon=False, fontsize=9, title="All links 100G",
        bbox_to_anchor=(0.5, -0.04), ncol=3)
    ax.set_title(TITLE, fontsize=13)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    g = build_graph()
    lines, ok = verify(g)
    text = "\n".join([TITLE, "=" * len(TITLE), ""] + lines +
                     ["", "RESULT: " + ("all requirements met" if ok else "REQUIREMENT FAILED")])
    print(text)
    with open(os.path.join(HERE, "report.txt"), "w") as f:
        f.write(text + "\n")
    draw(g, os.path.join(HERE, "backbone_20node_model.png"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
