# network-graphs

NetworkX network models and graphics. Each model lives in its own folder with
its own README.

| Model | Description |
|---|---|
| [te-latency-differential](te-latency-differential/) | Diverse A/B paths to cloud edge, no IGP metrics only metric is latency.  Model best diverse paths, best diverse paths with lowest latency delta, and link failures that increase latency differential above usable buffer and merge |
| [20node-4dc-model](20node-4dc-model/) | 20-node 100G backbone (N1–N20) on US metros with data centers at N1, N4, N16 and N20: geographically spread DCs, exactly 4 links per DC, links optimized for route km with at least 2 node- and link-disjoint paths between every DC pair |
| [20node-latency-analysis](20node-latency-analysis/) | Latency on the 20node-4dc-model backbone: estimated link latency from geographic distance (route km × 4.9 µs/km) and the lowest-latency node- and link-disjoint A/B paths between every data-center pair, with a table and path maps |
| [20node-capacity-analysis](20node-capacity-analysis/) | 12-month simulated link load on the 20node-4dc-model backbone: JPEG-XS/MPEG-TS video between data centers on traffic-engineered diverse A/B paths (ST 2022-7) held to 35–60% per link, plus 2–11+ hour content delivery jobs between data centers and POPs held to 10–25%, with monthly load maps, trend charts and CSVs |
| [20node-mae](20node-mae/) | Per-link MAE capacity analysis of the 20node-capacity-analysis link load with mae_analysis.py from sdncoder/capacity: trigger = 80% target − 2G MAE, 300 Mb/s growth every 2 weeks, 12-week lead time; headroom map, load vs trigger chart, order dates and growth graphs for flagged links |
| [20node-event-forecast](20node-event-forecast/) | Prophet forecast (hourly, per link direction) of the 20node-capacity-analysis load with 10 four-hour live events from network-models demand-forecast added: events enter at N3 Los Angeles, N8 Dallas, N14 Atlanta and N18 New York and ride diverse A/B paths to the N4 Chicago Prod Hub; topology load maps before and after, hourly forecast charts and backtest MAE |
