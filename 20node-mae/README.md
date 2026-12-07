# 20-node backbone: per-link MAE capacity analysis

Runs every link of the [20node-4dc-model](../20node-4dc-model/) backbone
(34 × 100G links, data centers at **N1 Seattle, N4 Chicago, N16 Albuquerque,
N20 Miami**) through the MAE method in
[sdncoder/capacity mae-capacity](https://github.com/sdncoder/capacity/tree/main/mae-capacity).
The load is the link load in [20node-capacity-analysis](../20node-capacity-analysis/).
The forecast's mean absolute error (MAE) is kept as a safety buffer below the target,
and the analysis says when each link reaches it and when to order.

```
trigger          = capacity × target − MAE        = 100G × 80% − 2G = 78G
headroom         = trigger − current p95
weeks to trigger = headroom / weekly growth
order by         = weeks to trigger − lead time
```

All code is in [mae_20node.py](mae_20node.py). It calls `mae_analysis()`,
`report()` and `graph()` from [mae_analysis.py](mae_analysis.py), a copy of the
capacity repo's script without changes. Results are in [report.txt](report.txt) and
[mae_results.csv](mae_results.csv). [links.csv](links.csv) is the input in
mae_analysis.py's topology format, so
`python3 mae_analysis.py topology links.csv` gives the same answer.

## Inputs (every link)

| Input | Value |
|---|---|
| Current load | December 2026 total p95 (video + content, busier direction) from [link_load_monthly.csv](../20node-capacity-analysis/link_load_monthly.csv) |
| Circuit | 100G |
| Target utilization | 80% (80G) |
| MAE | 2G |
| Growth | 300 Mb/s every 2 weeks (0.15G a week), the same on every link |
| Lead time | 12 weeks |
| Analysis date | Dec 7, 2026 |

## 1. Headroom on the topology

![MAE headroom per link](mae_map.png)

Each label is the link's headroom to the 78G trigger. Negative means the link is
already past it.

## 2. Load against the trigger

![Current load vs trigger](mae_headroom.png)

## Results

| Link | Metros | Now | Headroom | Trigger in | Order by | Status |
|---|---|---|---|---|---|---|
| N8–N12 | Dallas – St. Louis | 79.6G | −1.6G | now | 12 wks ago | **OVER TRIGGER**: reroute now + expedite |
| N7–N10 | Denver – Kansas City | 78.7G | −0.7G | now | 12 wks ago | **OVER TRIGGER**: reroute now + expedite |
| N5–N8 | Phoenix – Dallas | 77.3G | +0.7G | 5 wks (Jan 7, 2027) | 7 wks ago | **LATE**: expedite order + TE stopgap |
| N10–N11 | Kansas City – Minneapolis | 70.3G | +7.7G | 51 wks | Sep 8, 2027 | OK |
| N13–N14 | Nashville – Atlanta | 70.2G | +7.8G | 52 wks | Sep 10, 2027 | OK |
| 11 other video links | | 61.8–69.7G | +8.3 to +16.2G | 56–108 wks | Oct 2027 – Oct 2028 | OK |
| 18 content-only links | | 8.0–24.9G | +53 to +70G | 6.8–8.9 years | 2033–2035 | OK |

Every link is listed in [report.txt](report.txt).

### What it shows

- **Three links need action now.** All three are the video links that carry three DC
  pairs plus a full content load, the same ones flagged in the capacity analysis.
  - **Dallas–St. Louis and Denver–Kansas City are already past the 78G
    trigger.** At 0.3G every 2 weeks they cross 80G in about 3 and 9 weeks. With a
    12-week lead time a new circuit can't land before then. Move video off them
    (TE) now and expedite the circuits.
  - **Phoenix–Dallas has 0.7G left** and reaches the trigger around Jan 7, 2027.
    The order is already 7 weeks late.
- **Order now: none.** Nothing sits in the 1.8G band (12 weeks × 0.15G) between late
  and OK, because the video links fall into two groups: 77–80G and 70G or less.
- **The next 13 video links have 7.7–16G of headroom**, so their orders come due
  from September 2027 (Kansas City–Minneapolis, Nashville–Atlanta) to October
  2028 (Houston–Kansas City).
- **The 18 content-only links are not a concern.** The content TE holds them at
  25% or less, so at 300 Mb/s every 2 weeks they're more than six years from the
  trigger.

### Sensitivity: the model's own growth

The flat 300 Mb/s is lower than the capacity model's Jul–Dec trend on the video
links, which is 0.35–0.62G every 2 weeks. At that trend the three flagged links
don't change, but the next 13 reach the trigger 8–49 weeks sooner (37–65 weeks
instead of 51–108). The first orders then come due around June 2027, not September.
The table is in [report.txt](report.txt). Content-only links grow 0.0–0.2G every
2 weeks in the model, so they stay years away either way.

## 3. Flagged links: growth to order and through lead time

Made by `graph()` from mae_analysis.py, one for each link that isn't OK.

| | | |
|---|---|---|
| ![N8-N12](graphs/N8-N12.png) | ![N7-N10](graphs/N7-N10.png) | ![N5-N8](graphs/N5-N8.png) |

## Assumptions

- **Load is simulated.** The current load is the December 2026 total p95 from the
  20node-capacity-analysis simulation, not measured traffic.
- **One growth rate everywhere.** 300 Mb/s every 2 weeks on every link, as Cliff
  specified, not a fitted trend per link (see Sensitivity).
- **Busier direction.** Links are full duplex, and the load is the busier direction.
- **No failure case.** This is the normal-state network. Video is hitless on
  diverse A/B paths (ST 2022-7), so a single failure doesn't move video, but
  content would move.

## Run

```bash
pip install networkx matplotlib pyshp numpy
python 20node-mae/mae_20node.py
```

Settings at the top of the script: `LOAD_MONTH`, `TARGET_UTIL`, `MAE_G`,
`SLOPE_2WK_G`, `LEAD_WKS`, `TODAY`.
