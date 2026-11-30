# Low Latency Prem-to-Cloud Plan2

NetworkX model of a low-latency premises-to-cloud backbone. It extends the [Plan1](../lowlatency-plan1/) footprint to eleven sites (**A1–A11**) by adding **A11** as a second core hub, with AWS and Internet on-ramps. Two dotted region boxes group related sites. Each circuit is modeled and drawn on its own, and every circuit gets an estimated one-way latency on its own diverse path.

Site names are anonymized (same numbering as Plan1) and the layout is schematic.

![Low Latency Prem-to-Cloud Plan2](lowlatency_plan2_model.png)

## Files

| File | Purpose |
|---|---|
| `lowlatency_plan2_model.py` | Builds the graph, prints the resilience and latency report, checks line and region visibility, and renders the PNG |
| `export_drawio.py` | Writes the same model as an uncompressed draw.io file (opens in draw.io and imports into Lucidchart), including the region boxes |
| `lowlatency_plan2_model.png`, `lowlatency_plan2.drawio`, `report.txt` | Generated drawing, draw.io file and report |

```bash
pip install networkx matplotlib
python lowlatency-plan2/lowlatency_plan2_model.py
python lowlatency-plan2/export_drawio.py
```

## The network

| Element | Detail |
|---|---|
| Sites (11) | A1–A11. White circles; A1, A2, A7, A8 and A9 have a CGX badge |
| Regions | **Region 1** = A2 + A3; **Region 2** = A8 + A9 + A10. Dotted boxes |
| Backbone | 24 links, 36 circuits. Each circuit is its own straight parallel line, labelled `circuits \| one-way ms` |
| On-ramps | 7 AWS and Internet edges, 2 circuits each: AWS East at A11 and A7, AWS West at A3 and A1, and Internet at A2, A5 and A7 |

### How it differs from Plan1

- **A11 is a second hub.** Its 8 new links (13 circuits) go to A2, A3, A4, A5, A6, A1, A7 and A9.
- **A3 is lighter.** Its links to A1, A7, A6 and A9 are gone, so A3 now reaches A2, A4, A5, A11 and A8.
- **A4–A5 and A6–A7 are gone.** A6 now connects only to A2 and A11.
- **Circuit counts changed.**
  - Up: A2–A6 and A3–A4 each go to 2.
  - Down: A2–A4, A2–A5 and A2–A7 each go to 1, and A1–A7 goes from 4 to 2.
- **Region 2 homing:** A2 has a circuit to each of A8 and A9, A3 has one to A8, and A11 has one to A9.
- **The on-ramps moved.** AWS East is at A11 and A7 (Plan1: A3 and A7). AWS West is at A3 and A1 (Plan1: A2 and A1). Internet is no longer at A1 or A9.

## One-way latency estimates

Each link label reads `circuits | one-way ms`, with a range when the link's circuits take routes of different lengths. Cloud labels give the latency to the assumed AWS region. Internet hand-offs are local, so they show the circuit count only.

**Method.** Each circuit gets its own route:

- **Circuit 1** on a link takes the direct route between the two sites.
- **Each further circuit** takes its own, progressively longer diverse route.
- **One-way ms** = route km × 1.3 route factor × 4.9 µs/km (light in single-mode fiber). Propagation only; equipment, queueing and serialization delay are excluded.
- **AWS on-ramps** run to the assumed region: AWS East = us-east-1, AWS West = us-west-2.
- Values are pre-computed from the real site locations, which aren't published, and stored in `CIRCUIT_MS` in the model script.

**Estimated latency by link** (fastest to slowest):

| Link | Type | Circuits | One-way ms |
|---|---|---:|---:|
| A11–AWS East | AWS on-ramp | 2 | 0.03–0.05 |
| A2–A4 | Backbone | 1 | 0.05 |
| A2–A3 | Backbone | 2 | 0.09–0.10 |
| A3–A4 | Backbone | 2 | 0.13–0.14 |
| A8–A10 | Backbone | 1 | 0.13 |
| A9–A10 | Backbone | 1 | 0.19 |
| A6–A11 | Backbone | 2 | 0.28–0.29 |
| A8–A9 | Backbone | 2 | 0.30–0.31 |
| A2–A5 | Backbone | 1 | 0.39 |
| A3–A5 | Backbone | 2 | 0.47–0.49 |
| A2–A6 | Backbone | 2 | 2.1 |
| A3–A11 | Backbone | 2 | 2.2 |
| A2–A11 | Backbone | 2 | 2.2–2.3 |
| A4–A11 | Backbone | 1 | 2.3 |
| A5–A11 | Backbone | 2 | 2.6–2.7 |
| A1–AWS West | AWS on-ramp | 2 | 8.3–8.6 |
| A11–A7 | Backbone | 1 | 9.5 |
| A7–AWS East | AWS on-ramp | 2 | 9.5–9.9 |
| A2–A7 | Backbone | 1 | 11.3 |
| A11–A1 | Backbone | 2 | 23.3–24.1 |
| A3–AWS West | AWS on-ramp | 2 | 23.4–24.2 |
| A1–A7 | Backbone | 2 | 23.9–24.7 |
| A2–A1 | Backbone | 2 | 25.1–25.9 |
| A4–A1 | Backbone | 1 | 25.1 |
| A2–A9 | Backbone | 1 | 35.3 |
| A2–A8 | Backbone | 1 | 35.5 |
| A3–A8 | Backbone | 1 | 35.6 |
| A9–A11 | Backbone | 1 | 37.6 |

## How it is modeled

- **`nx.MultiGraph` with one edge per circuit.** Each edge carries `circuit` and `of` (for example, circuit 2 of 2), so circuit counts come straight from the graph.
- **Regions.** `REGIONS` defines each dotted box: its member sites, padding, and where the label sits. Each box wraps its sites and their CGX badges.
- **Schematic layout.** Site positions are schematic, not geographic.
- **Visibility checks.** Every run confirms that no line passes behind a site or cloud it doesn't connect to, and that no outside node falls inside a region box.
- **Label placement.** Each `circuits | ms` label is placed along its link where it crosses the fewest other lines, sites, badges and labels.

## Key findings

- **No single points of failure.** The backbone stays connected after losing any one site or any one link (node and edge connectivity are both 2).
- **Two hubs: A2 and A11.** A2 has 13 backbone circuits to 9 sites, A11 has 13 to 8, and A3 has 9 to 5.
- **Region 2 has 4 single circuits back to the core**: A2–A8, A2–A9, A3–A8 and A11–A9. A10 is reachable only through A8 and A9.
- **12 single-circuit links.** See `report.txt` for the full list.
- **A11 sits next to AWS East** (about 0.05 ms), so Region 1 reaches AWS East in about 2.2 ms via A11.
- **AWS West is about 8.3 ms from A1 but about 23.4 ms from A3**, so the A1 on-ramp is the low-latency path to AWS West.
