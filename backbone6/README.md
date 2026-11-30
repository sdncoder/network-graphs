# Backbone6 — 13-site backbone + AWS East / West

NetworkX model of a 13-site backbone core with two AWS cloud on-ramps.
Sites are anonymized as **A1–A13**, numbered west to east (then north to
south) across the schematic. Positions are schematic, not geographic.

![Backbone6 model](backbone6_model.png)

## Topology

| Element | Count | Style |
|---|---|---|
| Backbone sites | 13 (A1–A13) | White nodes, labelled |
| AWS East / AWS West | 2 | Grey cloud shapes |
| Backbone links | 24 | Dark lines, labelled with estimated one-way latency |
| AWS links | 4 | Blue lines, labelled with estimated one-way latency |

AWS homing (set in `CLOUDS` in the script):

| Cloud | Assumed region | Homed to |
|---|---|---|
| AWS East | us-east-1 | A13, A12 |
| AWS West | us-west-2 | A2, A3 |

## Latency estimate

Each link carries an estimated one-way propagation delay, pre-computed from
the site locations and stored in the script (`LINKS` and `CLOUDS`):

```
latency_ms = great_circle_km × 1.3 (route factor) × 4.9 µs/km (fiber) / 1000
```

This covers fiber propagation only. Equipment, queueing and serialization
delay are excluded. AWS links are measured from the site to the assumed AWS
region.

## Largest A/B latency differential (no link/node failure)

For every site, the script finds the lowest-total-latency pair of paths to
AWS East that share **no links, no transit sites and no AWS on-ramp**
(Suurballe-style min-cost flow on a node-split graph). Path A is the faster
path, Path B the slower one, and the differential is B − A.

The largest differential is at **A13: 19.1 ms**.

| Path | Latency | Route |
|---|---|---|
| A | 2.2 ms | A13 → AWS East |
| B | 21.3 ms | A13 → A8 → A11 → A12 → AWS East |

![Largest A/B latency differential to AWS East](backbone6_ab_differential.png)

## Run

```bash
pip install networkx matplotlib
python backbone6_model.py backbone6_model.png backbone6_ab_differential.png
```

The script prints node and link counts, every backbone and AWS link with its
latency, the A/B latencies and differential for every site, and saves both
drawings.
