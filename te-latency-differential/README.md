# Traffic-engineered latency differential analysis

How far apart in latency are a site's two diverse paths (A and B) to AWS East,
how small can that gap be made from A6, what is the gap between A6's best
diverse low-latency paths, and which link failures push it past **60 ms
round-trip**? Each case is
run two ways: with both paths exiting to AWS at **one POP (A13)**, and with
the paths exiting at **two POPs (A13 and A12)**.

All code is in [te_latency_differential.py](te_latency_differential.py).
Full results are in [report.txt](report.txt).

## 1. Topology

![Topology](te_latency_differential_model.png)

| | |
|---|---|
| Backbone sites | 13, anonymized A1–A13 (positions are schematic, not geographic) |
| Backbone links | 24 |
| AWS East (us-east-1) | On-ramps at A13 (2.2 ms) and A12 (9.5 ms), one-way |
| AWS West (us-west-2) | On-ramps at A2 and A3 (drawn, not analyzed) |
| Link latency | Estimated one-way fiber propagation: great-circle km × 1.3 route factor × 4.9 µs/km. Equipment and queueing delay are excluded. |
| Best path | Lowest latency (no IGP metrics). RTT = 2 × one-way. |

**Python:** `LINKS`, `CLOUDS`, `SITE_POS`, `CLOUD_POS`, `build_graph()`,
`draw_model()`.

## 2. Diverse A/B paths from A6 (no failure)

Source site: **A6**. The model lists every diverse pair of paths from A6 to
AWS East (no shared links or transit sites) and picks two:

- **Lowest latency:** the pair with the lowest combined A + B latency
- **Lowest delta:** the pair with the smallest gap between A and B
  (B − A)

Path A is the faster path, Path B the slower one. All values are round-trip.

### Single POP: A and B both exit at A13

393 diverse pairs. Both paths share A13's on-ramp to AWS East.

| Pick | Path A (RTT) | Path B (RTT) | Delta |
|---|---|---|---|
| Lowest latency | 19.0 ms: A6 → A13 | 20.6 ms: A6 → A11 → A8 → A13 | 1.6 ms |
| **Lowest delta** | 55.3 ms: A6 → A5 → A7 → A9 → A11 → A8 → A13 | 56.8 ms: A6 → A3 → A4 → A10 → A13 | **1.5 ms** |

All paths end A13 → AWS East.

![A6, single POP](te_latency_differential_a6_single_pop.png)

The lowest-delta pair saves only 0.1 ms of delta but adds about 36 ms to both
paths. With a single POP, the lowest-latency pair is already almost balanced.

### Dual POP: A and B exit at A13 and A12

434 diverse pairs. One path exits at A13, the other at A12, so the paths
share nothing.

| Pick | Path A (RTT) | Path B (RTT) | Delta |
|---|---|---|---|
| Lowest latency | 19.0 ms: A6 → A13 → AWS East | 43.6 ms: A6 → A9 → A12 → AWS East | 24.6 ms |
| **Lowest delta** | 65.4 ms: A6 → A9 → A7 → A12 → AWS East | 65.5 ms: A6 → A3 → A4 → A10 → A8 → A13 → AWS East | **0.1 ms** |

![A6, dual POP](te_latency_differential_a6_dual_pop.png)

With two POPs, the paths can be balanced to 0.1 ms, but only by routing both
the long way round: each path is about 65 ms, compared with 19.0 ms for the
fastest path. If B is held at its fastest dual-POP latency (43.6 ms), the
smallest delta possible is 23.0 ms.

### Single vs. dual POP from A6

| | Single POP (A13) | Dual POP (A13 + A12) |
|---|---|---|
| Lowest-latency pair delta | 1.6 ms (19.0 / 20.6 ms) | 24.6 ms (19.0 / 43.6 ms) |
| Lowest-delta pair delta | 1.5 ms (55.3 / 56.8 ms) | 0.1 ms (65.4 / 65.5 ms) |
| Shared risk | A13 on-ramp | None |

[report.txt](report.txt) also lists the five lowest-delta pairs for each, and
the lowest-latency pair for every site.

**Python:** `SOURCE` (A6), `source_pairs()` (lists every diverse pair),
`lowest_latency()`, `lowest_delta()`, `report_source()`, `draw_source()`,
`draw_case()`.

## 3. Best diverse low-latency paths from A6 (no failure)

This test builds the pair the way a TE head-end would: take the
lowest-latency path as **Path A**, then remove Path A's links and transit
sites and take the lowest-latency path that's left as **Path B**. Each path
is the fastest it can be, and the delta is the gap between them.

### Single POP: A and B both exit at A13

| Path | Route | RTT |
|---|---|---|
| A (lowest latency) | A6 → A13 → AWS East | 19.0 ms |
| B (lowest latency, diverse from A) | A6 → A11 → A8 → A13 → AWS East | 20.6 ms |
| **Delta** | | **1.6 ms** |

Path B only adds a 5.8 ms hop to A11 and a near-zero hop to A8 before
reaching A13, so the two paths land within 1.6 ms of each other.

### Dual POP, for comparison

| Path | Route | RTT |
|---|---|---|
| A (lowest latency) | A6 → A13 → AWS East | 19.0 ms |
| B (lowest latency, diverse from A, exits at A12) | A6 → A9 → A12 → AWS East | 43.6 ms |
| **Delta** | | **24.6 ms** |

![A6, lowest-latency A then diverse B](te_latency_differential_a6_sequential.png)

For A6 this gives the same pairs as the lowest-latency pick in section 2: the
fastest path and the fastest diverse backup also make the fastest pair. In
other networks the two methods can differ, because picking Path A first can
block a better Path B.

**Python:** `sequential_pair()`, `report_sequential()`, `draw_sequential()`.

## 4. Failure analysis: 60 ms differential

Each of the 24 backbone links and both AWS East on-ramps fails one at a time.
After each failure the lowest-latency diverse pair is recomputed, and any
pair with an A/B delta over **60 ms RTT** is flagged.

### Single POP (A13): 1 failure over 60 ms

| Failure | Site | Path A (RTT) | Path B (RTT) | Delta |
|---|---|---|---|---|
| Link A8-A10 | A10 | 4.6 ms: A10 → A13 → AWS East | 71.2 ms: A10 → A4 → A3 → A6 → A13 → AWS East | **66.5 ms** |

Two more failures come close: A6-A13 (59.5 ms at A11) and A10-A13 (57.9 ms at
A10). If the **A13 on-ramp fails, no site can reach AWS East** at all.

![Single POP, failures over 60 ms](te_latency_differential_fail_single_pop.png)

### Dual POP (A13 + A12): 2 failures over 60 ms

| Failure | Site | Path A (RTT) | Path B (RTT) | Delta |
|---|---|---|---|---|
| Link A8-A10 | A10 | 4.6 ms: A10 → A13 → AWS East | 90.0 ms: A10 → A4 → A5 → A7 → A12 → AWS East | **85.3 ms** |
| Link A10-A13 | A10 | 13.3 ms: A10 → A8 → A13 → AWS East | 90.0 ms: A10 → A4 → A5 → A7 → A12 → AWS East | **76.7 ms** |

The worst failure outside A10 is 46.2 ms (A3, with A3-A4 down). If **either
on-ramp fails, no site has a diverse pair**, since AWS East has only two.

![Dual POP, failures over 60 ms](te_latency_differential_fail_dual_pop.png)

### What it shows

- **A10 is the weak site in both designs.** Its short links to A8 and A13 are
  its only nearby routes; lose one and its Path B runs west through A4.
- **Single POP has the smaller worst case** (66.5 ms vs. 85.3 ms), but it
  depends on one on-ramp.
- **Dual POP survives an on-ramp loss** on a single path, but not with
  diversity. A third AWS East on-ramp would fix that.

**Python:** `scenarios()` (one link down at a time), `diverse_pair()`, `pair_for()`, `run_tests()` (threshold
`DELTA_LIMIT_RTT_MS`), `report()`, `draw_over()`, `draw_case()`.

## Run

```bash
pip install networkx matplotlib
python te_latency_differential.py [output_dir]
```

Settings at the top of the script: `TARGET` (AWS East), `SAME_POP` (A13),
`SOURCE` (A6) and `DELTA_LIMIT_RTT_MS` (60).
