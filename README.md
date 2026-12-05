# network-graphs

NetworkX network models and graphics. Each model lives in its own folder with
its own README.

| Model | Description |
|---|---|
| [srlg-failure-latency](srlg-failure-latency/) | SRLG failure and latency (formerly backbone6): 13-site backbone (sites A1–A13) + AWS East and AWS West on-ramps; link and sample-SRLG failure tests that find diverse A/B paths to AWS East with a round-trip latency delta over 60 ms |
| [lowlatency-plan2](lowlatency-plan2/) | Low Latency Prem-to-Cloud Plan2: 8-site backbone with two core hubs, AWS and Internet on-ramps, one line per circuit, one region box, per-circuit one-way latency on diverse paths |
