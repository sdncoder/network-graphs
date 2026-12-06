# network-graphs

NetworkX network models and graphics. Each model lives in its own folder with
its own README.

| Model | Description |
|---|---|
| [te-latency-differential](te-latency-differential/) | Diverse A/B paths to cloud edge, no IGP metrics only metric is latency.  Model best diverse paths, best diverse paths with lowest latency delta, and link failures that increase latency differential above usable buffer and merge |
| [lowlatency-plan2](lowlatency-plan2/) | Low Latency Prem-to-Cloud Plan2: 8-site backbone with two core hubs, AWS and Internet on-ramps, one line per circuit, one region box, per-circuit one-way latency on diverse paths |
| [backbone-20node-dc](backbone-20node-dc/) | 20-node 100G backbone (N1–N20) with data centers at N1, N4, N16 and N20: maximally separated DCs, exactly 4 links per DC, 4 node- and link-disjoint paths between every DC pair, with requirement checks |
