# network-graphs

NetworkX network models and graphics. Each model lives in its own folder with
its own README.

| Model | Description |
|---|---|
| [te-latency-differential](te-latency-differential/) | Diverse A/B paths to cloud edge, no IGP metrics only metric is latency.  Model best diverse paths, best diverse paths with lowest latency delta, and link failures that increase latency differential above usable buffer and merge |
| [20node-4dc-model](20node-4dc-model/) | 20-node 100G backbone (N1–N20) on US metros with data centers at N1, N4, N16 and N20: geographically spread DCs, exactly 4 links per DC, links optimized for route km with at least 2 node- and link-disjoint paths between every DC pair |
| [20node-latency-analysis](20node-latency-analysis/) | Latency on the 20node-4dc-model backbone: estimated link latency from geographic distance (route km × 4.9 µs/km) and the lowest-latency node- and link-disjoint A/B paths between every data-center pair, with a table and path maps |
