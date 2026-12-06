# 20-node 100G backbone with four data centers

NetworkX model of a 20-node backbone (**N1–N20**, every link 100G) with data
centers at **N1, N4, N16 and N20**. The topology keeps the data centers as far
apart as the node count allows, gives each one exactly 4 links, and gives every
data-center pair 4 diverse paths.

Positions are schematic, not geographic.

![20-node backbone](backbone_20node_model.png)

## Files

| File | Purpose |
|---|---|
| `backbone_20node_model.py` | Builds the graph, checks every requirement, prints the report and renders the PNG. Exits non-zero if a check fails |
| `backbone_20node_model.png`, `report.txt` | Generated drawing and report |

```bash
pip install networkx matplotlib
python backbone-20node-dc/backbone_20node_model.py
```

## Design

| Element | Detail |
|---|---|
| Nodes | 20: 4 data centers (blue squares) and 16 transit nodes (white circles) |
| Links | 40 × 100G (4.0 Tb/s): 16 DC access links and 24 transit links |
| Home nodes | Each DC links to its own 4 transit nodes. N1: N2, N3, N5, N6. N4: N7–N10. N16: N11–N14. N20: N15, N17–N19 |
| Inter-cluster links | Every home node has one link into each of the other three clusters, so each cluster pair has 4 links |
| Degree | Every node, DC or transit, has exactly 4 links |

**How it is diverse.** The four home sets don't overlap and together cover all
16 transit nodes. No transit node touches two DCs, and no DC links straight to
another DC, so every DC pair is 3 hops apart. With 4 DCs × 4 links on 20
nodes, 3 hops is the most separation possible.

**How it is optimized.** Any one-to-one pairing of two clusters' home nodes
gives those two DCs 4 node-disjoint 3-hop paths. Of the 24 possible pairings
for each cluster pair, the model picks the one with the shortest total link
length, then the fewest crossings (`_cluster_matching`).

## Results

All checks pass (full output in [report.txt](report.txt)).

| Check | Result |
|---|---|
| R1–R3, R5: 20 nodes, all 100G, DCs at N1/N4/N16/N20, 4 links per DC | Pass |
| R4: no DC–DC link, no shared transit neighbor, DC pairs ≥ 3 hops apart | Pass |
| R6: diverse paths per DC pair, not transiting another DC | **4** node- and link-disjoint paths for all 6 pairs (2 required). Shortest diverse pair is 3 + 3 hops for every pair |
| Single link or transit node failure | Every DC pair stays connected |
| Backbone connectivity | 4-node-connected; diameter 3 hops |

## Assumptions

- **A1.** Positions are schematic. "Diverse" is measured in topology terms (shared nodes, shared links, hop distance), not in fiber routes or conduits.
- **A2.** "Diverse paths" means node- **and** link-disjoint. DC-to-DC paths may not transit a third DC.
- **A3.** One 100G circuit per link, no parallel circuits, link cost of 1 hop.
- **A4.** Transit nodes are capped at 4 links, like the DCs.

## Trade-off

The two diagonal cluster pairs (N1–N20 and N4–N16) get 4 direct links each
(dashed). Those 8 links are the longest in the design. If they turn out to be
too long or costly on real routes, the diagonal pairs can drop to 2 links
each and still keep ≥ 2 diverse paths through the neighboring clusters.

Capacity under failures is not modeled yet: it needs DC-to-DC traffic demand.
