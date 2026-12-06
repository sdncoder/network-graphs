# 20-node 100G backbone with four data centers

NetworkX model of a 20-node backbone (**N1–N20**, every link 100G) on 20
geographically diverse US metros, with data centers at **N1, N4, N16 and
N20**. The model picks the data-center metros, gives each exactly 4 links,
and chooses the remaining links for the lowest route km while every data-center
pair keeps at least 2 diverse paths.

![20-node backbone](backbone_20node_model.png)

## Files

| File | Purpose |
|---|---|
| `backbone_20node_model.py` | Picks DC metros, optimizes the links, checks every requirement, prints the report and renders the map. Exits non-zero if a check fails |
| `backbone_20node_model.png`, `report.txt` | Generated map and report (the report lists every link with its km) |

```bash
pip install networkx matplotlib pyshp
python backbone-20node-dc/backbone_20node_model.py
```

The state outlines (Natural Earth 1:110m, public domain) download once into
`.basemap/`. Without network access the map draws without them.

## Result

| Element | Detail |
|---|---|
| Data centers | **N1 Seattle, N4 Chicago, N16 Albuquerque, N20 Miami**. Closest pair is 1,815 km apart |
| Links | 34 × 100G (3.4 Tb/s), 38,851 route km |
| DC links | Exactly 4 per DC. Denver is the only transit metro linked to two DCs (Seattle and Albuquerque) |
| Diverse paths | Every DC pair has 2 to 4 node- and link-disjoint paths that don't pass through another DC |
| Failures | Every DC pair stays connected after any single link or node failure, and after any two link failures |
| Transit nodes | 3 or 4 links each |

All checks pass. Paths, km and every link are in [report.txt](report.txt).

## How it is built

1. **DC metros.** Of all 4-metro sets, take the one whose closest pair is
   farthest apart, where each DC can also get 4 links that don't run through
   another metro. (Boston and Washington DC can't: their links would run
   through New York or each other.)
2. **DC links.** Min-cost flow gives each DC its 4 links: fewest transit
   metros shared between DCs first, then lowest km.
3. **Transit links.** Start from every link up to 2,600 route km that doesn't
   run through a third metro, then remove links longest first while every
   requirement still holds. Removing any further link would break one.

## Assumptions

- **A1.** 20 US metros, listed in `METROS`. Link km = great-circle km × 1.3 route factor.
- **A2.** "Diverse DCs" means geographic spread first (largest closest-pair distance). After that, no DC-to-DC link and as few shared transit metros as geography allows.
- **A3.** "Diverse paths" means node- **and** link-disjoint. A path between two DCs may not pass through a third DC.
- **A4.** Every transit node has at least 3 links.
- **A5.** One 100G circuit per link. Paths are chosen by shortest route km.
- **A6.** No link runs straight through another metro (within 3% of the 2-hop route), because the fiber would land there.

Capacity under failures is not modeled yet: it needs DC-to-DC traffic demand.
