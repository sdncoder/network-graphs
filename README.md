# network-graphs

NetworkX network models and graphics. Each model lives in its own folder with
its own README.

| Model | Description |
|---|---|
| [demand-forecast](demand-forecast/) | Event demand forecast: bandwidth needed per live event, concurrent demand into the production hub and one-line-per-stream transport paths for ten remote productions (carriers and channels named generically) |
| [backbone6](backbone6/) | 13-site backbone (sites A1–A13) + AWS East and AWS West on-ramps, estimated latency on every link, and the largest diverse A/B latency differential to AWS East |
| [lowlatency-plan2](lowlatency-plan2/) | Low Latency Prem-to-Cloud Plan2: 11-site backbone with two core hubs, AWS and Internet on-ramps, one line per circuit, two region boxes, per-circuit one-way latency on diverse paths |
