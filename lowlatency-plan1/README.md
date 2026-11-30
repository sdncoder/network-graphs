# Low Latency Prem-to-Cloud Plan1

NetworkX model of a low-latency premises-to-cloud backbone: ten sites (**A1–A10**) with AWS and Internet on-ramps. Two dotted region boxes group related sites. Each circuit is modeled and drawn on its own, so a link with 2 or 4 circuits shows as 2 or 4 parallel lines, and every circuit gets an estimated one-way latency on its own diverse path.

Site names are anonymized and the layout is schematic.

![Low Latency Prem-to-Cloud Plan1](lowlatency_plan1_model.png)

## Files

| File | Purpose |
|---|---|
| `lowlatency_plan1_model.py` | Builds the graph, prints the resilience and latency report, checks line and region visibility, and renders the PNG |
| `export_drawio.py` | Writes the same model as an uncompressed draw.io file (opens in draw.io and imports into Lucidchart), including the region boxes |
| `lowlatency_plan1_model.png`, `lowlatency_plan1.drawio`, `report.txt` | Generated drawing, draw.io file and report |

```bash
pip install networkx matplotlib
python lowlatency-plan1/lowlatency_plan1_model.py
python lowlatency-plan1/export_drawio.py
```

## The network

| Element | Detail |
|---|---|
| Sites (10) | A1–A10. White circles; A1, A2, A7, A8 and A9 have a CGX badge |
| Regions | **Region 1** = A2 + A3; **Region 2** = A8 + A9 + A10. Dotted boxes |
| Backbone | 22 links, 34 circuits. Straight parallel lines, one per circuit, labelled `circuits \| one-way ms` |
| On-ramps | 9 AWS and Internet edges, 2 circuits each. AWS West at A2 and A1, AWS East at A3 and A7, Internet at A2, A1, A7, A5 and A9 |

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
| A2–A4 | Backbone | 2 | 0.05–0.07 |
| A2–A3 | Backbone | 2 | 0.09–0.10 |
| A3–A4 | Backbone | 1 | 0.13 |
| A8–A10 | Backbone | 1 | 0.13 |
| A9–A10 | Backbone | 1 | 0.19 |
| A8–A9 | Backbone | 2 | 0.30–0.31 |
| A4–A5 | Backbone | 1 | 0.34 |
| A2–A5 | Backbone | 2 | 0.39–0.40 |
| A3–A5 | Backbone | 2 | 0.47–0.49 |
| A3–A6 | Backbone | 1 | 2.0 |
| A2–A6 | Backbone | 1 | 2.1 |
| A3–AWS East | AWS on-ramp | 2 | 2.1–2.2 |
| A1–AWS West | AWS on-ramp | 2 | 8.3–8.6 |
| A6–A7 | Backbone | 1 | 9.5 |
| A7–AWS East | AWS on-ramp | 2 | 9.5–9.9 |
| A3–A7 | Backbone | 2 | 11.2–11.6 |
| A2–A7 | Backbone | 2 | 11.3–11.6 |
| A2–AWS West | AWS on-ramp | 2 | 23.4–24.2 |
| A1–A7 | Backbone | 4 | 23.9–30.1 |
| A3–A1 | Backbone | 2 | 25.0–25.9 |
| A2–A1 | Backbone | 2 | 25.1–25.9 |
| A4–A1 | Backbone | 1 | 25.1 |
| A2–A9 | Backbone | 1 | 35.3 |
| A3–A9 | Backbone | 1 | 35.4 |
| A2–A8 | Backbone | 1 | 35.5 |
| A3–A8 | Backbone | 1 | 35.6 |

## How it is modeled

- **`nx.MultiGraph` with one edge per circuit.** Each edge carries `circuit` and `of` (for example, circuit 2 of 4), so circuit counts come straight from the graph.
- **Regions.** `REGIONS` defines each dotted box: its member sites, padding, and where the label sits. Each box wraps its sites and their CGX badges.
- **Schematic layout.** Site positions are schematic, not geographic.
- **Visibility checks.** Every run confirms that no line passes behind a site or cloud it doesn't connect to, and that no outside node falls inside a region box.
- **Label placement.** Each `circuits | ms` label is placed along its link where it crosses the fewest other lines, sites, badges and labels.

## Key findings

- **No single points of failure.** The backbone stays connected after losing any one site or any one link (node and edge connectivity are both 2).
- **Region 1 is the core.** A2 has 13 backbone circuits to 8 sites, and A3 has 12 circuits to 8 sites.
- **Region 2 has 4 single circuits back to Region 1**: A2–A8, A2–A9, A3–A8 and A3–A9. A10 is reachable only through A8 and A9.
- **A1–A7 is the heaviest link**, with 4 circuits.
- **12 single-circuit links.** See `report.txt` for the full list.
- **AWS West is about 8.3 ms from A1 but about 23.4 ms from A2**, so the A1 on-ramp is the low-latency path to AWS West. AWS East is about 2.1 ms from A3.
- **Diverse routes add about 3–4% on long-haul links.** A1–A7's 4th circuit is the outlier at about 30 ms against 24 ms on the direct route.
