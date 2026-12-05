# Traffic-engineered latency differential analysis

How far apart in latency are a site's two diverse paths (A and B) to AWS East,
and which link failures push that gap past **60 ms round-trip**? Each case is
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

## 2. Diverse A/B paths (no failure)

For each site, the model finds the lowest-latency pair of paths to AWS East
that share no links and no transit sites (min-cost flow, `diverse_pair()`).
Path A is the faster path, Path B the slower one, and the **delta is B − A**.

### Single POP: A and B both exit at A13

Both paths reach A13 by different backbone routes, then share A13's on-ramp to
AWS East. A13 itself isn't listed, since it is the exit POP.

| Site | Path A (RTT) | Path B (RTT) | Delta |
|---|---|---|---|
| **A11** | 9.0 ms: A11 → A8 → A13 | 30.6 ms: A11 → A6 → A13 | **21.6 ms** |
| A12 | 28.1 ms: A12 → A11 → A8 → A13 | 43.5 ms: A12 → A9 → A6 → A13 | 15.4 ms |
| A9 | 19.8 ms: A9 → A8 → A13 | 31.1 ms: A9 → A6 → A13 | 11.2 ms |
| A10 | 4.6 ms: A10 → A13 | 13.3 ms: A10 → A8 → A13 | 8.6 ms |
| A2 | 54.8 ms: A2 → A3 → A6 → A13 | 62.3 ms: A2 → A7 → A9 → A8 → A13 | 7.5 ms |
| A7 | 34.2 ms: A7 → A9 → A8 → A13 | 40.1 ms: A7 → A5 → A6 → A13 | 5.9 ms |
| A5 | 35.5 ms: A5 → A6 → A13 | 38.8 ms: A5 → A7 → A9 → A8 → A13 | 3.3 ms |
| A6 | 19.0 ms: A6 → A13 | 20.6 ms: A6 → A11 → A8 → A13 | 1.6 ms |
| A4 | 37.7 ms: A4 → A10 → A13 | 38.1 ms: A4 → A3 → A6 → A13 | 0.3 ms |
| A3 | 37.8 ms: A3 → A6 → A13 | 38.0 ms: A3 → A4 → A10 → A13 | 0.2 ms |
| A1 | 56.8 ms: A1 → A3 → A6 → A13 | 56.8 ms: A1 → A4 → A10 → A13 | 0.0 ms |
| A8 | 8.9 ms: A8 → A10 → A13 | 8.9 ms: A8 → A13 | 0.0 ms |

All paths end A13 → AWS East.

![Single POP, no failure](te_latency_differential_nofail_single_pop.png)

### Dual POP: A and B exit at A13 and A12

The two paths also use different AWS East on-ramps, so they share nothing.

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

![Dual POP, no failure](te_latency_differential_nofail_dual_pop.png)

### Single vs. dual POP

| | Single POP (A13) | Dual POP (A13 + A12) |
|---|---|---|
| Largest delta | 21.6 ms (A11) | 38.2 ms (A13) |
| Sites under 1 ms delta | 4 (A1, A3, A4, A8) | 0 |
| Shared risk | A and B share the A13 on-ramp | None |

A single exit POP keeps A and B closer in latency because both pay the same
2.2 ms on-ramp. Dual POP is fully diverse, but every Path B that lands on A12
pays its longer 9.5 ms on-ramp.

**Python:** `diverse_pair()`, `pair_for()`, `run_tests()` (no-failure
scenario), `report()`, `draw_nofail()`, `draw_case()`.

## 3. Failure analysis: 60 ms differential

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

**Python:** `scenarios()` (one link down at a time), `run_tests()` (threshold
`DELTA_LIMIT_RTT_MS`), `report()`, `draw_over()`, `draw_case()`.

## Run

```bash
pip install networkx matplotlib
python te_latency_differential.py [output_dir]
```

Settings at the top of the script: `TARGET` (AWS East), `SAME_POP` (A13) and
`DELTA_LIMIT_RTT_MS` (60).
