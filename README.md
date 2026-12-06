# network-graphs

NetworkX network models and graphics. Each model lives in its own folder with
its own README.

| Model | Description |
|---|---|
| [te-latency-differential](te-latency-differential/) | Diverse A/B paths to cloud edge, no IGP metrics only metric is latency.  Model best diverse paths, best diverse paths with lowest latency delta, and link failures that increase latency differential above usable buffer and merge |
| [capacity-model](capacity-model/) | Capacity model on the te-latency-differential topology: 6-month simulated trend with DC sites A1, A6, A10, A12; diverse A/B live video (DC↔DC and to AWS East), single-path IGP SPF file transfers, monthly growth, utilization trend, 3- and 6-month MAE backtests, and order-now / plan triggers for a 90-day circuit lead time |
| [prophet-forecast](prophet-forecast/) | Prophet demand forecast routed with NetworkX: forecasts each capacity-model flow with an event calendar (sports nights, release days, marquee events), routes the forecast normally and under every single-link failure, compares MAE with a straight-line trend, and gives runway and order status per link |
| [lowlatency-plan2](lowlatency-plan2/) | Low Latency Prem-to-Cloud Plan2: 8-site backbone with two core hubs, AWS and Internet on-ramps, one line per circuit, one region box, per-circuit one-way latency on diverse paths |
