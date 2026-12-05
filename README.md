# network-graphs

NetworkX network models and graphics. Each model lives in its own folder with
its own README.

| Model | Description |
|---|---|
| [te-latency-differential](te-latency-differential/) | Traffic-engineered latency differential analysis (formerly backbone6): 13-site backbone (sites A1–A13) + AWS East and AWS West on-ramps; no-failure A/B latency differential to AWS East for every site (split on-ramps and same-POP egress at A13), then single-link failure tests that flag diverse A/B paths with a round-trip delta over 60 ms |
| [lowlatency-plan2](lowlatency-plan2/) | Low Latency Prem-to-Cloud Plan2: 8-site backbone with two core hubs, AWS and Internet on-ramps, one line per circuit, one region box, per-circuit one-way latency on diverse paths |
