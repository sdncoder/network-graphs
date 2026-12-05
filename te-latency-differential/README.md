# Traffic-engineered latency differential analysis

NetworkX latency analysis of a 13-site backbone (formerly *backbone6*) with
two AWS cloud on-ramps, in two parts:

1. **No-failure analysis:** with every link up, each site's best
   (lowest-latency) pair of diverse A/B paths to **AWS East**, and the latency
   differential between them, two ways:
   - **1a. Same POP:** A and B both egress at A13
   - **1b. Diverse POPs:** A and B egress at different AWS East POPs
     (A13 and A12)
2. **Failure analysis:** fail every link one at a time, recompute each site's
   diverse A/B paths, and flag any pair whose **round-trip latency delta is
   over 60 ms**.

Sites are anonymized as **A1–A13**, numbered west to east (then north to
south). Positions are schematic, not geographic.

![Traffic-engineered latency differential analysis model](te_latency_differential_model.png)

## Topology

**Python:** data `LINKS`, `CLOUDS`, `SITE_POS`, `CLOUD_POS`; graph `build_graph()`; drawing `draw_model()` → `te_latency_differential_model.png`.

| Element | Count | Style |
|---|---|---|
| Backbone sites | 13 (A1–A13) | White nodes, labelled |
| AWS East / AWS West | 2 | Grey cloud shapes |
| Backbone links | 24 | Dark lines, labelled with estimated one-way latency |
| AWS links | 4 | Blue lines, labelled with estimated one-way latency |

| Cloud | Assumed region | Homed to |
|---|---|---|
| AWS East | us-east-1 | A13, A12 |
| AWS West | us-west-2 | A2, A3 |

## Diverse A/B paths

**Python:** `diverse_pair()` (min-cost flow), with helpers `path_cost()`, `key()`, `link_name()`.

For each site, the script finds the lowest-total-latency pair of paths that
share **no links and no transit sites** (Suurballe-style min-cost flow on a
node-split graph). In 1a both paths end at the same AWS East POP (A13) and
share its on-ramp; in 1b and the failure analysis they also share no AWS
on-ramp. Path A is the faster path, Path B the slower one, and the
differential (delta) is B − A. Latencies below are round-trip
(RTT = 2 × one-way).

## 1. No-failure analysis

### 1a. Same POP: A and B both egress at A13

**Python:** `same_pop_rows()` (uses `SAME_POP` = A13); table in `report()`; drawing `draw_same_pop()` → `te_latency_differential_same_pop.png`.

Here both paths egress to AWS East at **A13**. For each site, the script finds
the best pair of diverse backbone paths to A13, then both paths take A13's
2.2 ms on-ramp. Only the backbone legs differ, so the differential drops for
most sites. The largest is **21.6 ms (A11)**, compared with 38.2 ms with diverse POPs
(1b).

| Site | Path A (RTT) | Path B (RTT) | Delta | Diverse POPs (1b) |
|---|---|---|---|---|
| **A11** | 9.0 ms: A11 → A8 → A13 → AWS East | 30.6 ms: A11 → A6 → A13 → AWS East | **21.6 ms** | 29.2 ms |
| A12 | 28.1 ms: A12 → A11 → A8 → A13 → AWS East | 43.5 ms: A12 → A9 → A6 → A13 → AWS East | 15.4 ms | 9.0 ms |
| A9 | 19.8 ms: A9 → A8 → A13 → AWS East | 31.1 ms: A9 → A6 → A13 → AWS East | 11.2 ms | 11.7 ms |
| A10 | 4.6 ms: A10 → A13 → AWS East | 13.3 ms: A10 → A8 → A13 → AWS East | 8.6 ms | 37.9 ms |
| A2 | 54.8 ms: A2 → A3 → A6 → A13 → AWS East | 62.3 ms: A2 → A7 → A9 → A8 → A13 → AWS East | 7.5 ms | 12.2 ms |
| A7 | 34.2 ms: A7 → A9 → A8 → A13 → AWS East | 40.1 ms: A7 → A5 → A6 → A13 → AWS East | 5.9 ms | 4.7 ms |
| A5 | 35.5 ms: A5 → A6 → A13 → AWS East | 38.8 ms: A5 → A7 → A9 → A8 → A13 → AWS East | 3.3 ms | 8.0 ms |
| A6 | 19.0 ms: A6 → A13 → AWS East | 20.6 ms: A6 → A11 → A8 → A13 → AWS East | 1.6 ms | 24.6 ms |
| A4 | 37.7 ms: A4 → A10 → A13 → AWS East | 38.1 ms: A4 → A3 → A6 → A13 → AWS East | 0.3 ms | 19.1 ms |
| A3 | 37.8 ms: A3 → A6 → A13 → AWS East | 38.0 ms: A3 → A4 → A10 → A13 → AWS East | 0.2 ms | 19.3 ms |
| A1 | 56.8 ms: A1 → A3 → A6 → A13 → AWS East | 56.8 ms: A1 → A4 → A10 → A13 → AWS East | 0.0 ms | 16.5 ms |
| A8 | 8.9 ms: A8 → A10 → A13 → AWS East | 8.9 ms: A8 → A13 → AWS East | 0.0 ms | 29.3 ms |

A13 is the egress POP itself and isn't listed.

![Same-POP egress at A13: largest A/B differential](te_latency_differential_same_pop.png)

**Trade-off.** Egressing at the same POP shrinks the differential at 10 of 12
sites (A3, A4 and A1 go from 16–19 ms to under 1 ms). But A and B now
share the A13 on-ramp, so a failure of A13 or its AWS East link takes down
both paths. A12 and A7 get worse, because their Path B has to cross the
network to reach A13 instead of using the nearby A12 on-ramp.

### 1b. Diverse POPs: A and B egress at A13 and A12

**Python:** `run_tests()`, "No failure" scenario from `scenarios()`; table in `report()`; drawing `draw_baseline()` → `te_latency_differential_baseline.png`.

With every link up, the A/B differential ranges from 4.7 ms (A7) to **38.2 ms
(A13)**. No site is near the 60 ms threshold.

| Site | Path A (RTT) | Path B (RTT) | Delta |
|---|---|---|---|
| **A13** | 4.5 ms: A13 → AWS East | 42.7 ms: A13 → A8 → A11 → A12 → AWS East | **38.2 ms** |
| A10 | 4.6 ms: A10 → A13 → AWS East | 42.5 ms: A10 → A8 → A11 → A12 → AWS East | 37.9 ms |
| A8 | 8.9 ms: A8 → A13 → AWS East | 38.2 ms: A8 → A11 → A12 → AWS East | 29.3 ms |
| A11 | 9.0 ms: A11 → A8 → A13 → AWS East | 38.2 ms: A11 → A12 → AWS East | 29.2 ms |
| A6 | 19.0 ms: A6 → A13 → AWS East | 43.6 ms: A6 → A9 → A12 → AWS East | 24.6 ms |
| A3 | 37.8 ms: A3 → A6 → A13 → AWS East | 57.1 ms: A3 → A4 → A5 → A7 → A12 → AWS East | 19.3 ms |
| A4 | 37.7 ms: A4 → A10 → A13 → AWS East | 56.9 ms: A4 → A5 → A7 → A12 → AWS East | 19.1 ms |
| A1 | 56.8 ms: A1 → A3 → A6 → A13 → AWS East | 73.3 ms: A1 → A2 → A7 → A12 → AWS East | 16.5 ms |
| A2 | 54.8 ms: A2 → A3 → A6 → A13 → AWS East | 67.0 ms: A2 → A7 → A12 → AWS East | 12.2 ms |
| A9 | 19.8 ms: A9 → A8 → A13 → AWS East | 31.5 ms: A9 → A12 → AWS East | 11.7 ms |
| A12 | 19.1 ms: A12 → AWS East | 28.1 ms: A12 → A11 → A8 → A13 → AWS East | 9.0 ms |
| A5 | 35.5 ms: A5 → A6 → A13 → AWS East | 43.5 ms: A5 → A7 → A12 → AWS East | 8.0 ms |
| A7 | 34.2 ms: A7 → A9 → A8 → A13 → AWS East | 38.9 ms: A7 → A12 → AWS East | 4.7 ms |

Every pair splits across the two AWS East on-ramps: one path lands at A13
(2.2 ms one-way to AWS East) and the other at A12 (9.5 ms). Sites closest to
A13 (A13, A10, A8, A11) have the largest differential, because their Path A
is very short and their Path B has to cross to A12.

![No failure: largest A/B differential](te_latency_differential_baseline.png)

## 2. Failure analysis

**Python:** `scenarios()` (one link down at a time), `run_tests()` (threshold `DELTA_LIMIT_RTT_MS`); results in `report()`; drawing `draw_over()` and `draw_case()` → `te_latency_differential_worst.png`.

| Test | Scenarios |
|---|---|
| Single link | Each of the 24 backbone links and both AWS East on-ramps, one at a time |

After each failure the diverse A/B pair is recomputed using only the links
still up.

### Failures over 60 ms RTT delta

Two link failures push a site's A/B delta over 60 ms. Both hit **A10**: once
its short links to A8 or A13 are lost, its only diverse Path B runs west to A4
and around the south of the network.

| Failure | Site | Path A (RTT) | Path B (RTT) | Delta |
|---|---|---|---|---|
| Link A8-A10 | A10 | 4.6 ms: A10 → A13 → AWS East | 90.0 ms: A10 → A4 → A5 → A7 → A12 → AWS East | **85.3 ms** |
| Link A10-A13 | A10 | 13.3 ms: A10 → A8 → A13 → AWS East | 90.0 ms: A10 → A4 → A5 → A7 → A12 → AWS East | **76.7 ms** |

![Failures over 60 ms RTT delta](te_latency_differential_worst.png)

Compared with no failure, A10's delta grows from 37.9 ms to 85.3 ms. The worst
single-link failure outside A10 is 46.2 ms (A3, when A3-A4 is down).

### Other finding

- **Losing either AWS East on-ramp leaves every site without a diverse pair.**
  AWS East is homed to only A13 and A12, so a third on-ramp (or a second
  region) is the fix.

The full results, including the worst delta for every scenario, are in
[report.txt](report.txt).

## Latency estimate

**Python:** constants `ROUTE_FACTOR` and `FIBER_US_PER_KM`; the per-link values are already computed in `LINKS` and `CLOUDS`.

Each link carries an estimated one-way propagation delay, pre-computed from
the site locations and stored in the script (`LINKS` and `CLOUDS`):

```
latency_ms = great_circle_km × 1.3 (route factor) × 4.9 µs/km (fiber) / 1000
RTT        = 2 × one-way
```

This covers fiber propagation only. Equipment, queueing and serialization
delay are excluded. AWS links are measured from the site to the assumed AWS
region.

## Python by section

All code is in [te_latency_differential.py](te_latency_differential.py).

| README section | Functions and data | Output |
|---|---|---|
| Topology | `LINKS`, `CLOUDS`, `SITE_POS`, `CLOUD_POS`, `build_graph()`, `draw_model()` | `te_latency_differential_model.png` |
| Diverse A/B paths | `diverse_pair()`, `path_cost()`, `key()`, `link_name()` | — |
| 1a. Same POP | `same_pop_rows()`, `draw_same_pop()` | `te_latency_differential_same_pop.png` |
| 1b. Diverse POPs | `scenarios()` (No failure), `run_tests()`, `draw_baseline()` | `te_latency_differential_baseline.png` |
| 2. Failure analysis | `scenarios()`, `run_tests()`, `draw_over()`, `draw_case()` | `te_latency_differential_worst.png` |
| All results tables | `report()` | `report.txt` |
| Drawing helpers | `pos_all()`, `fmt_ms()`, `draw_cloud()`, `edge_label()`, `site_labels()`, `footer()` | — |
| Run order | `main()` | all of the above |

## Run

```bash
pip install networkx matplotlib
python te_latency_differential.py te_latency_differential_model.png te_latency_differential_baseline.png te_latency_differential_same_pop.png te_latency_differential_worst.png report.txt
```

The threshold is `DELTA_LIMIT_RTT_MS` (60) and the target cloud is `TARGET`
(AWS East), both at the top of the script.
