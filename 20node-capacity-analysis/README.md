# 20-node backbone: 12-month capacity analysis

Simulated one year (Jan–Dec 2026, hourly) of traffic on the
[20node-4dc-model](../20node-4dc-model/) backbone (34 × 100G links, data
centers at **N1 Seattle, N4 Chicago, N16 Albuquerque, N20 Miami**) and the
load it puts on every link, month by month. Two kinds of traffic:

- **Video** between data centers: JPEG-XS over MPEG-TS, sent hitlessly on
  two diverse paths (SMPTE ST 2022-7), traffic-engineered so every link that
  carries video sits between **35% and 60%**.
- **Content delivery** between data centers and POPs (peering hand-off):
  file jobs of **2 to 11+ hours** that start and stop, held to **10–25%** of a link.

All code is in [capacity_analysis.py](capacity_analysis.py). Every number is in
[report.txt](report.txt), [link_load_monthly.csv](link_load_monthly.csv)
(per link and month) and [link_load_daily.csv](link_load_daily.csv) (per link
and day). The data is a seeded simulation, not measurement.

## 1. Link load on the topology, December

![December link load](link_load_map.png)

Each label is the link's **total** load (video + content) in December: the
95th percentile of hourly load in the busier direction. Same map for January:
[link_load_map_jan.png](link_load_map_jan.png). All 12 months:
[link_load_monthly_maps.png](link_load_monthly_maps.png).

## 2. 12-month trend

![12-month trend](link_load_trend.png)

| | January | December |
|---|---|---|
| Video, 16 links that carry it (mean / p95) | 37.5–45.2% / 39.4–47.5% | 45.8–55.2% / 48.2–58.3% |
| Content, all 34 links (p95, median link) | 18.3% | 22.4% |
| Total, busiest link (p95) | N8–N12 Dallas–St. Louis 68% | N8–N12 Dallas–St. Louis 80% |

![Total load per link and month](link_load_heatmap.png)

![December by traffic type](link_load_december.png)

### What it shows

- **Video stays in its 35–60% band on every video link, every month**, and
  rises steadily as channels are added (29–39 channels per DC pair in January, 35–45 in December).
- **The three busiest links all reach 77–80% in December**: Dallas–St. Louis,
  Denver–Kansas City and Phoenix–Dallas. Each carries video for three DC
  pairs plus a full content load. These are the first links to upgrade or to
  move video off.
- **Content p95 never passes 25%** because the content TE holds jobs
  back: 5.8% of jobs waited for capacity, 1.6 hours on average, and none waited
  more than a day.
- **Two links fall below the 10% content floor**: Cleveland–Boston
  (6–9% all year) and San Francisco–Los Angeles (9.7% in January only). Shorter
  paths carry Boston's and Los Angeles' content, so these links are rarely the
  best choice. 395 of 408 link-months are inside 10–25%.
- **18 links carry no video** (the TE solution keeps video off them), so their
  load is content only, 8–25%.

## 3. Video traffic engineering

| DC pair | Path A | A RTT | Path B | B RTT | Channels Jan → Dec | Gb/s Jan → Dec |
|---|---|---|---|---|---|---|
| N1–N4 | N1 → N7 → N10 → N11 → N4 | 48.0 ms | N1 → N3 → N5 → N8 → N12 → N4 | 61.7 ms | 25 HD + 4 UHD → 30 HD + 5 UHD | 11.2 → 13.7 |
| N1–N16 | N1 → N7 → N16 | 27.8 ms | N1 → N3 → N5 → N16 | 33.8 ms | 34 HD + 5 UHD → 38 HD + 7 UHD | 14.7 → 18.0 |
| N1–N20 | N1 → N7 → N10 → N9 → N20 | 65.4 ms | N1 → N3 → N5 → N8 → N12 → N13 → N14 → N20 | 78.4 ms | 25 HD + 4 UHD → 30 HD + 5 UHD | 11.2 → 13.7 |
| N4–N16 | N4 → N11 → N10 → N7 → N16 | 34.0 ms | N4 → N12 → N8 → N5 → N16 | 41.5 ms | 25 HD + 4 UHD → 30 HD + 5 UHD | 11.2 → 13.7 |
| N4–N20 | N4 → N12 → N13 → N14 → N20 | 27.4 ms | N4 → N11 → N10 → N9 → N20 | 48.8 ms | 34 HD + 5 UHD → 38 HD + 7 UHD | 14.7 → 18.0 |
| N16–N20 | N16 → N7 → N10 → N9 → N20 | 51.4 ms | N16 → N5 → N8 → N12 → N13 → N14 → N20 | 58.1 ms | 25 HD + 4 UHD → 30 HD + 5 UHD | 11.2 → 13.7 |

Gb/s is per direction, and each stream runs on both A and B. A and B share no
link and no transit node, and neither passes through a third data center.

**Why not the lowest-latency A/B pairs** from
[20node-latency-analysis](../20node-latency-analysis/)? With those, three DC
pairs stack on Seattle–Denver, Seattle–Los Angeles and Nashville–Atlanta while
Chicago–Nashville and Chicago–Cleveland carry one, and the N1–N4 pair would
get no video at all if links were kept even. The most-loaded video link ends up
at twice the load of the least-loaded one. Then no growth plan keeps every video link inside 35–60%. The TE
step gives up some latency (worst case N4–N20 path B, 48.8 ms against 31.5 ms)
so that every video link carries 1.0–1.25× the load of the least-loaded one.

## How it is built

1. **Topology.** Load the base model and link latency from
   [20node-latency-analysis](../20node-latency-analysis/).
2. **Video TE.** For each DC pair, list every node- and link-disjoint A/B pair
   within 2.2× the fastest path and 40 ms RTT A/B skew. One MILP picks one A/B
   pair and a demand per DC pair: lowest total latency, with every video link
   between 1× and 1.25× the least-loaded video link (`video_te()`).
3. **Video growth.** Channels are added month by month so the least-loaded
   link averages 37.5% in January and the busiest link's p95 is 58% in
   December. Live events add 6–15% for a few evening hours (`video_hourly()`).
4. **Content jobs.** About 140,000 jobs a year, placed hour by hour on the
   least-loaded of the 3 shortest paths. A job waits when content would pass
   25% or total load would pass 90% on any link (`simulate_content()`).
5. **Load.** Per link and month: mean and p95 of hourly load in the busier
   direction (`monthly()`); report, CSVs and charts.

## Assumptions

- **V1. Hitless protection.** Every video stream runs on both paths (ST 2022-7),
  so a single failure never interrupts a channel or moves video traffic.
- **V2. Bitrates.** JPEG-XS at 250 Mb/s (HD 1080p59.94) and 1 Gb/s
  (UHD 2160p59.94). MPEG-TS plus RTP/UDP/IP/Ethernet adds 9.2%, so HD = 0.273
  Gb/s and UHD = 1.092 Gb/s on the wire. About 40% of each pair's Gb/s is UHD.
- **V3. Video mix.** Mostly 24/7 channels. Every DC pair sends the same channels in
  both directions.
- **C1. POPs.** POPs are the 16 transit nodes. Content flows DC → POP. Large metros
  (Los Angeles, San Francisco, Dallas, Atlanta, Washington DC, New York) start
  1.6× more jobs. Half the jobs come from the nearest DC, half from one of
  the other three.
- **C2. Jobs.** Each job runs 2 h + lognormal: median 5 h, 7% past 11 h, cap
  20 h, at 1–3 Gb/s. More jobs start overnight (22:00–06:00 Eastern), and the
  job count grows 40% over the year.
- **M1. Load.** Links are full duplex. A link's load is its busier direction. The
  monthly figure is the p95 of hourly load (busy hours), and the mean is also
  reported.

## Run

```bash
pip install networkx matplotlib pyshp numpy scipy
python 20node-capacity-analysis/capacity_analysis.py
```

Takes about 30 seconds. Settings at the top of the script: bands, `VIDEO_SPREAD`,
`VIDEO_JAN_MEAN`, `VIDEO_DEC_P95`, `CONTENT_CAP`, `TOTAL_CAP`, job size,
growth and `SEED`.
