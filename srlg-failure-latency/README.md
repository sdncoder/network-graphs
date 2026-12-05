# SRLG failure and latency

NetworkX failure tests on a 13-site backbone (formerly *backbone6*) with two
AWS cloud on-ramps. The model fails every link one at a time, then fails each
SRLG (a group of links that share a physical risk, such as a conduit, and so
fail together). After each failure it recomputes every site's diverse A/B
paths to **AWS East** and flags any pair whose **round-trip latency delta is
over 60 ms**.

Sites are anonymized as **A1–A13**, numbered west to east (then north to
south). Positions are schematic, not geographic.

![SRLG failure and latency model](srlg_failure_latency_model.png)

## Topology

| Element | Count | Style |
|---|---|---|
| Backbone sites | 13 (A1–A13) | White nodes, labelled |
| AWS East / AWS West | 2 | Grey cloud shapes |
| Backbone links | 24 | Dark lines, labelled with estimated one-way latency |
| AWS links | 4 | Blue lines, labelled with estimated one-way latency |
| Sample SRLGs | 6 | Coloured bands under the links they group |

| Cloud | Assumed region | Homed to |
|---|---|---|
| AWS East | us-east-1 | A13, A12 |
| AWS West | us-west-2 | A2, A3 |

## Sample SRLGs

These are **sample groups for modelling, not real conduit data**. Each one
groups links that leave the same metro in the same direction. Most have
near-identical latency, which is a sign of a shared route. Replace `SRLGS` in
the script with real SRLG data when it's available.

| SRLG | Links | Shared risk |
|---|---|---|
| SRLG-1 | A1-A3, A1-A4 | A1 eastbound (same 9.5 ms route) |
| SRLG-2 | A3-A6, A4-A10 | A3/A4 metro eastbound |
| SRLG-3 | A6-A11, A6-A13 | A6 eastbound |
| SRLG-4 | A7-A9, A7-A12 | A7 eastbound |
| SRLG-5 | A9-A8, A9-A11 | A9 to the A8/A11 metro (same 5.43 ms route) |
| SRLG-6 | A10-A8, A13-A8 | A10/A13 metro to A8 (same 2.2 ms route) |

## Failure tests

| Test | Scenarios |
|---|---|
| Baseline | No failure |
| Single link | Each of the 24 backbone links and both AWS East on-ramps, one at a time |
| SRLG | Each of the 6 sample SRLGs (all its links down together) |

For every scenario and every site, the script finds the lowest-total-latency
pair of paths to AWS East that share **no links, no transit sites and no AWS
on-ramp** (Suurballe-style min-cost flow on a node-split graph), using only
the links still up. Path A is the faster path, Path B the slower one, and the
delta is B − A.

## Results

### Failures over 60 ms RTT delta

Three failures push a site's A/B delta over 60 ms. All three hit **A10**: once
its short links to A8 or A13 are lost, its only diverse Path B runs west to A4
and around the south of the network.

| Failure | Site | Path A (RTT) | Path B (RTT) | Delta |
|---|---|---|---|---|
| Link A8-A10 | A10 | 4.6 ms: A10 → A13 → AWS East | 90.0 ms: A10 → A4 → A5 → A7 → A12 → AWS East | **85.3 ms** |
| SRLG-6 (A8-A10, A8-A13) | A10 | 4.6 ms: A10 → A13 → AWS East | 90.0 ms: A10 → A4 → A5 → A7 → A12 → AWS East | **85.3 ms** |
| Link A10-A13 | A10 | 13.3 ms: A10 → A8 → A13 → AWS East | 90.0 ms: A10 → A4 → A5 → A7 → A12 → AWS East | **76.7 ms** |

![Failures over 60 ms RTT delta](srlg_failure_latency_worst.png)

With no failure, the largest delta is 38.2 ms RTT (A13). The worst single-link
failure outside A10 is 46.2 ms (A3, when A3-A4 is down).

### Other findings

- **A7's baseline A/B pair shares SRLG-4.** Path A uses A7-A12 and Path B uses
  A7-A9, so one conduit cut takes both paths down. The paths are link- and
  node-diverse, but not SRLG-diverse.
- **SRLG-1 leaves A1 with no diverse pair.** With A1-A3 and A1-A4 down, A1 is
  left on its single link to A2.
- **Losing either AWS East on-ramp leaves every site without a diverse pair.**
  AWS East is homed to only A13 and A12, so a third on-ramp (or a second
  region) is the fix.

The full results, including the worst delta for every scenario, are in
[report.txt](report.txt).

## Latency estimate

Each link carries an estimated one-way propagation delay, pre-computed from
the site locations and stored in the script (`LINKS` and `CLOUDS`):

```
latency_ms = great_circle_km × 1.3 (route factor) × 4.9 µs/km (fiber) / 1000
RTT        = 2 × one-way
```

This covers fiber propagation only. Equipment, queueing and serialization
delay are excluded. AWS links are measured from the site to the assumed AWS
region.

## Run

```bash
pip install networkx matplotlib
python srlg_failure_latency.py srlg_failure_latency_model.png srlg_failure_latency_worst.png report.txt
```

The threshold is `DELTA_LIMIT_RTT_MS` (60) and the target cloud is `TARGET`
(AWS East), both at the top of the script.
