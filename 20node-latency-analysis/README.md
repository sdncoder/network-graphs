# 20-node backbone: lowest-latency diverse DC paths

Uses the [20node-4dc-model](../20node-4dc-model/) topology unchanged (20 US
metros, 34 × 100G links, data centers at **N1 Seattle, N4 Chicago,
N16 Albuquerque, N20 Miami**), gives every link an estimated latency from its
geographic length, and finds the lowest-latency **A and B** paths between every
pair of data centers. A and B share no link and no transit node, and neither
passes through a third data center.

All code is in [latency_analysis.py](latency_analysis.py). Full results,
including every link's latency, are in [report.txt](report.txt).

## 1. Link latency

![Link latency](latency_map.png)

Each label is the link's estimated **one-way** latency in ms. Links run 2.0 ms
(New York–Boston) to 11.5 ms (Minneapolis–Boston).

## 2. Diverse A/B paths between data centers

All values are round-trip (RTT = 2 × one-way). Path A is the faster path of the
pair, Path B the slower one. RTT delta = B RTT − A RTT. The fiber floor is the straight-line distance at
the same speed with no route factor: no path can beat it.

| DC pair | Path A | A RTT | Path B | B RTT | RTT delta (B − A) | Fiber floor RTT |
|---|---|---|---|---|---|---|
| N1–N4 (Seattle–Chicago) | N1 → N7 → N10 → N11 → N4 | 48.0 ms | N1 → N3 → N5 → N8 → N12 → N4 | 61.7 ms | 13.7 ms | 27.3 ms |
| N1–N16 (Seattle–Albuquerque) | N1 → N7 → N16 | 27.8 ms | N1 → N3 → N5 → N16 | 33.8 ms | 6.0 ms | 18.7 ms |
| N1–N20 (Seattle–Miami) | N1 → N7 → N10 → N9 → N20 | 65.4 ms | N1 → N3 → N5 → N8 → N12 → N13 → N14 → N20 | 78.4 ms | 13.0 ms | 43.1 ms |
| N4–N16 (Chicago–Albuquerque) | N4 → N12 → N8 → N16 | 28.6 ms | N4 → N11 → N10 → N16 | 30.5 ms | 1.9 ms | 17.8 ms |
| N4–N20 (Chicago–Miami) | N4 → N13 → N14 → N20 | 25.0 ms | N4 → N15 → N17 → N20 | 31.5 ms | 6.5 ms | 18.8 ms |
| N16–N20 (Albuquerque–Miami) | N16 → N8 → N12 → N13 → N14 → N20 | 45.3 ms | N16 → N10 → N9 → N20 | 47.9 ms | 2.6 ms | 26.8 ms |

![All DC pairs](dc_paths_overview.png)

One drawing per pair: [N1–N4](dc_paths_N1_N4.png),
[N1–N16](dc_paths_N1_N16.png), [N1–N20](dc_paths_N1_N20.png),
[N4–N16](dc_paths_N4_N16.png), [N4–N20](dc_paths_N4_N20.png),
[N16–N20](dc_paths_N16_N20.png).

### What it shows

- **Seattle has the largest A/B gaps** (13.7 ms to Chicago, 13.0 ms to Miami).
  Its fast routes go east through Denver (N7), and its only diverse alternative
  runs south through Los Angeles and Phoenix.
- **Chicago–Albuquerque and Albuquerque–Miami are well balanced**
  (1.9 ms and 2.6 ms apart).
- **Albuquerque–Miami is the one pair where A is not the single fastest
  path.** The fastest path is N16 → N8 → N9 → N20 (36.5 ms RTT), but it uses
  both Dallas and Houston, and the best diverse path left after that is
  N16 → N10 → N11 → N19 → N18 → N20 at 72.5 ms (a 36 ms gap). Choosing both
  paths together gives 45.3 ms and 47.9 ms instead. A TE head-end that places
  A first and then looks for B would land on the 36.5 / 72.5 ms pair.
- For the other five pairs, A is the fastest path in the network and the
  "A first, then B" method gives the same pair.

## How it is built

1. Load the base model's graph (`build_graph()` in
   `../20node-4dc-model/backbone_20node_model.py`), so the two folders always
   use the same topology.
2. Set each link's latency from its route km (`build_graph()`).
3. For each DC pair, remove the other two DCs and solve the shortest pair of
   node- and link-disjoint paths as a min-cost flow on a node-split graph
   (Suurballe): lowest A + B latency (`disjoint_pair()`).
4. Compare with the "A first, then B" method (`sequential_pair()`), check
   diversity, write the report and draw the maps.

## Assumptions

- **L1.** Link km = great-circle km × 1.3 route factor (A1 in the base model).
- **L2.** Latency is one-way fiber propagation only, **4.9 µs per route km**
  (same factor as [te-latency-differential](../te-latency-differential/)).
  Equipment, serialization and queueing delay are excluded.
- **L3.** A and B are node- **and** link-disjoint and may not pass through a
  third data center.
- **L4.** "Lowest latency" means the lowest combined A + B latency. Path A is
  the faster path of the pair.
- **L5.** The fiber floor is great-circle km × 4.9 µs with no route factor.

## Run

```bash
pip install networkx matplotlib pyshp
python 20node-latency-analysis/latency_analysis.py
```

State outlines download once into `.basemap/` (see the base model). Settings
at the top of the script: `US_PER_KM` (4.9) and the path colors.
