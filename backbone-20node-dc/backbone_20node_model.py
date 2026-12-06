"""
20-node 100G backbone with four data centers, on geographic locations — NetworkX model.

Requirements (project instructions):
  1. 20-node backbone, N1..N20
  2. every link is 100G
  3. data centers (DCs) at N1, N4, N16, N20
  4. DCs as diverse from each other as possible
  5. every DC has exactly 4 links
  6. at least 2 diverse paths between every DC pair

ASSUMPTIONS (marked, not given in the requirements)
  A1. Nodes sit in 20 geographically diverse US metro areas (SITES). Link
      length is great-circle km x 1.3 route factor (fiber rarely runs straight).
  A2. DC diversity is geographic first: the 4 DC metros are the 4 of the 20
      whose closest pair is farthest apart (max-min distance) and can
      each get 4 links that don't run through another metro (A6). Topology
      diversity on top: no DC-to-DC link, and as few transit metros as
      geography allows link to two DCs.
  A6. No link runs straight through another metro (within 3% of the 2-hop
      route); fiber on that path would land in that metro.
  A3. "Diverse paths" means node- AND link-disjoint, and a path between two
      DCs may not pass through a third DC.
  A4. Every transit node has at least 3 links, so it has diverse paths of its
      own and is not a pass-through point.
  A5. One 100G circuit per link. Paths are chosen by shortest route km.

How the links are chosen (optimize())
  * DC access: each DC links to 4 transit "home" metros, assigned by
    min-cost flow: fewest metros shared between DCs first, then lowest km.
  * Transit links: candidates join every pair of transit metros up to
    MAX_CANDIDATE_KM apart whose link would not run through a third metro.
    Starting from all candidates, links are removed longest first whenever
    every requirement still holds. Removing any further link would break a
    requirement.

Run:  python backbone-20node-dc/backbone_20node_model.py
"""
import itertools
import math
import os
import urllib.request
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = "20-Node 100G Backbone, Data Centers at N1, N4, N16, N20"
LINK_GBPS = 100
ROUTE_FACTOR = 1.3
MAX_CANDIDATE_KM = 2600  # route km
THROUGH_LIMIT = 1.03     # a link within this factor of a 2-hop route runs through that metro
SHARE_PENALTY = 10 ** 6  # min-cost flow: sharing a home metro costs more than any km

# 20 metro areas, (lat, lon)
METROS = {
    "Seattle": (47.61, -122.33), "San Francisco": (37.77, -122.42),
    "Los Angeles": (34.05, -118.24), "Salt Lake City": (40.76, -111.89),
    "Phoenix": (33.45, -112.07), "Denver": (39.74, -104.99),
    "Albuquerque": (35.08, -106.65), "Dallas": (32.78, -96.80),
    "Houston": (29.76, -95.37), "Kansas City": (39.10, -94.58),
    "Minneapolis": (44.98, -93.27), "Chicago": (41.88, -87.63),
    "St. Louis": (38.63, -90.20), "Nashville": (36.16, -86.78),
    "Atlanta": (33.75, -84.39), "Miami": (25.76, -80.19),
    "Cleveland": (41.50, -81.69), "Washington DC": (38.91, -77.04),
    "New York": (40.71, -74.01), "Boston": (42.36, -71.06),
}
DCS = ["N1", "N4", "N16", "N20"]


def gc_km(p, q):
    (la1, lo1), (la2, lo2) = (map(math.radians, p), map(math.radians, q))
    h = (math.sin((la2 - la1) / 2) ** 2
         + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(h))


def metro_km(a, b):
    return gc_km(METROS[a], METROS[b]) * ROUTE_FACTOR


def metro_through(a, b):
    """True if a link a-b would run through another metro: some w with
    d(a,w) + d(w,b) < THROUGH_LIMIT x d(a,b). Real fiber would land there."""
    d = metro_km(a, b)
    return any(metro_km(a, w) + metro_km(w, b) < THROUGH_LIMIT * d
               for w in METROS if w not in (a, b))


def access_assignment(dc_metros):
    """Give each DC exactly 4 links to transit "home" metros by min-cost
    flow: fewest metros shared by two DCs first, then lowest total route km.
    A DC link may not run through another metro. None if impossible."""
    transit = [m for m in METROS if m not in dc_metros]
    f = nx.DiGraph()
    for dc in dc_metros:
        f.add_edge("src", dc, capacity=4, weight=0)
        for t in transit:
            if not metro_through(dc, t):
                f.add_edge(dc, t, capacity=1, weight=round(metro_km(dc, t)))
    for t in transit:
        f.add_edge(t, "dst", capacity=1, weight=0)                # 1st DC: free
        f.add_edge(t, f"{t}+", capacity=1, weight=SHARE_PENALTY)  # 2nd DC: penalty
        f.add_edge(f"{t}+", "dst", capacity=1, weight=0)
    flow = nx.max_flow_min_cost(f, "src", "dst")
    if sum(flow["src"].values()) < 16:
        return None
    return [(dc, t) for dc in dc_metros for t in transit if flow[dc].get(t)]


def pick_dc_metros():
    """A2: the 4 metros whose closest pair is farthest apart (max-min
    distance), among sets where every DC can get 4 links that don't run
    through another metro. Ties go to the larger total distance."""
    def spread(c):
        d = [gc_km(METROS[a], METROS[b]) for a, b in itertools.combinations(c, 2)]
        return (min(d), sum(d))
    ranked = sorted(itertools.combinations(METROS, 4), key=spread, reverse=True)
    return next(c for c in ranked if access_assignment(c))


def assign_names():
    """DCs get N1 (north-west), N4 (north-east), N16 (south-west), N20
    (south-east); the other 16 metros get the remaining numbers west to east."""
    dcs = pick_dc_metros()
    by_lon = sorted(dcs, key=lambda m: METROS[m][1])
    west, east = by_lon[:2], by_lon[2:]
    nw, sw = sorted(west, key=lambda m: -METROS[m][0])
    ne, se = sorted(east, key=lambda m: -METROS[m][0])
    names = {"N1": nw, "N4": ne, "N16": sw, "N20": se}
    rest = sorted((m for m in METROS if m not in dcs), key=lambda m: METROS[m][1])
    free = [f"N{i}" for i in range(1, 21) if f"N{i}" not in names]
    names.update(zip(free, rest))
    return names


SITES = assign_names()                        # node -> metro


def route_km(u, v):
    return gc_km(METROS[SITES[u]], METROS[SITES[v]]) * ROUTE_FACTOR


def passes_through(u, v):
    return metro_through(SITES[u], SITES[v])


def dc_access_links():
    node = {m: n for n, m in SITES.items()}
    return [(node[a], node[b]) for a, b in access_assignment([SITES[d] for d in DCS])]


def candidate_transit_links():
    transit = [n for n in SITES if n not in DCS]
    cands = []
    for u, v in itertools.combinations(transit, 2):
        d = route_km(u, v)
        if d > MAX_CANDIDATE_KM:
            continue
        if passes_through(u, v):
            continue
        cands.append((u, v))
    return cands


def make_graph(links):
    g = nx.Graph()
    for n in sorted(SITES, key=lambda s: int(s[1:])):
        lat, lon = METROS[SITES[n]]
        g.add_node(n, dc=n in DCS, metro=SITES[n], pos=(lon, lat))
    for u, v in links:
        g.add_edge(u, v, capacity_gbps=LINK_GBPS, km=round(route_km(u, v)), cost=round(route_km(u, v)))
    return g


def dc_pair_disjoint(g, a, b):
    others = [x for x in DCS if x not in (a, b)]
    sub = g.subgraph(n for n in g if n not in others)
    return nx.node_connectivity(sub, a, b) if nx.has_path(sub, a, b) else 0


def feasible(g, final=False):
    """Hard requirements: DC degree 4, transit degree >= 3 (A4), connected,
    >= 2 node-disjoint paths per DC pair avoiding the other DCs (A3)."""
    if any(g.degree(n) < (4 if n in DCS else 3) for n in g):
        return False
    if final and any(g.degree(n) != 4 for n in DCS):
        return False
    if not nx.is_connected(g):
        return False
    return all(dc_pair_disjoint(g, a, b) >= 2 for a, b in itertools.combinations(DCS, 2))


def optimize():
    access = dc_access_links()
    g = make_graph(access + candidate_transit_links())
    assert feasible(g), "candidate set too thin: raise MAX_CANDIDATE_KM or lower THROUGH_LIMIT"
    for u, v in sorted(g.edges, key=lambda e: -g.edges[e]["cost"]):
        if u in DCS or v in DCS:
            continue                      # DC access links are fixed at 4 per DC
        d = dict(g.edges[u, v])
        g.remove_edge(u, v)
        if not feasible(g):
            g.add_edge(u, v, **d)
    assert feasible(g, final=True)
    return g


def build_graph():
    return optimize()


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
    return sorted(paths, key=lambda p: sum(g.edges[x, y]["cost"] for x, y in zip(p, p[1:])))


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
    out.append("  DC metros (A2): " + ", ".join(f"{n} {SITES[n]}" for n in DCS))
    dkm = {(a, b): gc_km(METROS[SITES[a]], METROS[SITES[b]]) for a, b in itertools.combinations(DCS, 2)}
    out.append("  DC-to-DC straight-line km: " + ", ".join(f"{a}-{b} {d:,.0f}" for (a, b), d in dkm.items()))
    check(set(SITES[n] for n in DCS) == set(pick_dc_metros()),
          "R4  DCs are the 4 metros with the largest closest-pair distance that can each get 4 clean links (A2)")
    check(no_dc_dc, "R4a no direct DC-to-DC link")
    shared = sorted({t for a, b in itertools.combinations(DCS, 2) for t in nbr[a] & nbr[b]},
                    key=lambda s: int(s[1:]))
    out.append(f"  [INFO] R4b transit metros linked to two DCs: {len(shared)} "
               f"({', '.join(f'{t} {SITES[t]}' for t in shared) or 'none'}), the fewest "
               "possible without a DC link running through another metro (A6)")
    out.append("  [INFO] R4c DC-to-DC hops: " + ", ".join(f"{a}-{b} {h}" for (a, b), h in hops.items()))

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
        for tag, p in (("primary  ", p1), ("secondary", p2)):
            km = sum(g.edges[x, y]["km"] for x, y in zip(p, p[1:]))
            out.append(f"         {tag} ({len(p)-1} hops, {km:,} km): {' - '.join(p)}")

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
    pairs = list(itertools.combinations(g.edges, 2))
    cut = sum(1 for es in pairs
              if not all(nx.has_path(nx.restricted_view(g, [], list(es)), a, b)
                         for a, b in itertools.combinations(DCS, 2)))
    out.append(f"  [INFO] {cut} of {len(pairs)} possible double link failures cut off a DC pair")
    check(nx.node_connectivity(g) >= 2, f"whole backbone is {nx.node_connectivity(g)}-node-connected")

    out.append("")
    out.append("Summary")
    out.append(f"  nodes {g.number_of_nodes()}, links {g.number_of_edges()} x 100G, "
               f"total {g.number_of_edges() * LINK_GBPS / 1000:.1f} Tb/s of link capacity")
    degs = sorted({g.degree(n) for n in transit})
    check(min(degs) >= 3, f"A4  every transit node has >= 3 links (degrees {degs})")
    km = sum(d["km"] for *_, d in g.edges(data=True))
    out.append(f"  total route km {km:,}")
    for dc in DCS:
        homes = sorted(g.neighbors(dc), key=lambda s: int(s[1:]))
        out.append(f"  {dc:>3} {SITES[dc]:<13} home nodes: " +
                   ", ".join(f"{h} {SITES[h]} ({g.edges[dc, h]['km']:,} km)" for h in homes))
    out.append("")
    out.append("Links (route km)")
    for u, v, d in sorted(g.edges(data=True), key=lambda e: (int(e[0][1:]), int(e[1][1:]))):
        out.append(f"  {u:>3} {SITES[u]:<14} - {v:>3} {SITES[v]:<14} {d['km']:>6,} km  100G")
    out.append(f"  diameter {nx.diameter(g)} hops, avg shortest path "
               f"{nx.average_shortest_path_length(g):.2f} hops")
    return out, ok


# ---------------------------------------------------------------- drawing
DC_FILL = "#2a6fdb"
BLACK = "#1a1a1a"
BASEMAP_URL = ("https://naturalearth.s3.amazonaws.com/110m_cultural/"
               "ne_110m_admin_1_states_provinces_lakes.zip")
BASEMAP_DIR = os.path.join(os.path.dirname(HERE), ".basemap")


def state_outlines():
    """US state outlines (Natural Earth 1:110m, public domain), downloaded
    once into .basemap/. Returns [] if pyshp or the network is unavailable."""
    try:
        import shapefile
        os.makedirs(BASEMAP_DIR, exist_ok=True)
        zpath = os.path.join(BASEMAP_DIR, "ne_110m_states.zip")
        if not os.path.exists(zpath):
            urllib.request.urlretrieve(BASEMAP_URL, zpath)
        with zipfile.ZipFile(zpath) as z:
            names = {n.rsplit(".", 1)[-1]: n for n in z.namelist()}
            r = shapefile.Reader(shp=z.open(names["shp"]), dbf=z.open(names["dbf"]),
                                 shx=z.open(names["shx"]))
            rings = []
            for sr in r.shapeRecords():
                rec = sr.record.as_dict()
                if rec.get("iso_a2") != "US" or rec.get("name") in ("Alaska", "Hawaii"):
                    continue
                pts, parts = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
                rings += [pts[a:b] for a, b in zip(parts, parts[1:])]
            return rings
    except Exception as exc:  # offline: draw without the map
        print(f"(basemap skipped: {exc})")
        return []


# label offsets (lon, lat) for crowded metros; default is just below the node
LABEL_OFF = {"Chicago": (0.4, 1.35), "Boston": (0.9, 1.0), "New York": (2.6, -0.5),
             "Washington DC": (-0.6, -1.3), "Kansas City": (0, 1.3),
             "Nashville": (1.6, 0.6), "Albuquerque": (0, -1.4)}


def draw(g, path):
    pos = nx.get_node_attributes(g, "pos")
    fig, ax = plt.subplots(figsize=(13, 8))
    for ring in state_outlines():
        xs, ys = zip(*ring)
        ax.fill(xs, ys, facecolor="#f3f3f0", edgecolor="#c9c9c4", lw=0.6, zorder=0)
    nx.draw_networkx_edges(g, pos, edge_color=BLACK, width=1.8, ax=ax)
    transit = [n for n in g if n not in DCS]
    nx.draw_networkx_nodes(g, pos, nodelist=transit, node_color="white",
                           edgecolors=BLACK, linewidths=1.5, node_size=520, ax=ax)
    nx.draw_networkx_nodes(g, pos, nodelist=DCS, node_color=DC_FILL, node_shape="s",
                           edgecolors=BLACK, linewidths=1.5, node_size=760, ax=ax)
    nx.draw_networkx_labels(g, pos, labels={n: n for n in transit}, font_size=8, ax=ax)
    nx.draw_networkx_labels(g, pos, labels={n: n for n in DCS}, font_size=8.5,
                            font_color="white", font_weight="bold", ax=ax)
    for n, (x, y) in pos.items():
        dx, dy = LABEL_OFF.get(SITES[n], (0, -1.25))
        txt = SITES[n] + (" (DC)" if n in DCS else "")
        ax.text(x + dx, y + dy, txt, fontsize=8, ha="center", va="center",
                color=DC_FILL if n in DCS else "#444444",
                fontweight="bold" if n in DCS else "normal", zorder=5,
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.75, pad=0.6))
    km = sum(d["km"] for *_, d in g.edges(data=True))
    ax.set_title(f"{TITLE}\n{g.number_of_edges()} links, all 100G, {km:,} route km", fontsize=12)
    ax.set_xlim(-126, -66)
    ax.set_ylim(23.5, 50)
    ax.set_aspect(1 / math.cos(math.radians(38)))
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
