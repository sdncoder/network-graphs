# network-graphs

NetworkX network models and graphics. Each model lives in its own folder with
its own README.

| Model | Description |
|---|---|
| [te-latency-differential](te-latency-differential/) | Traffic-engineered latency differential analysis (formerly backbone6): 13-site backbone (sites A1–A13) + AWS East and AWS West on-ramps; A/B latency differential to AWS East with single-POP (A13) and dual-POP (A13 + A12) egress, with and without link failures; flags round-trip deltas over 60 ms |
| [lowlatency-plan2](lowlatency-plan2/) | Low Latency Prem-to-Cloud Plan2: 8-site backbone with two core hubs, AWS and Internet on-ramps, one line per circuit, one region box, per-circuit one-way latency on diverse paths |
