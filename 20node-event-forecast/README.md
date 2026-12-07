# 20-node backbone: Prophet forecast with 10 live events

Prophet forecast of every link in
[20node-capacity-analysis](../20node-capacity-analysis/), with the 10 live
events from `sdncoder/network-models` → `demand-forecast` added on top. Each
event runs 4 hours and enters the backbone at one of 4 access nodes, then
rides diverse A/B paths to the Prod Hub at the **N4 Chicago** data center.
All code is in [event_forecast.py](event_forecast.py). Every number is in
[report.txt](report.txt) and [event_forecast.csv](event_forecast.csv). History
is the capacity model's seeded simulation, not measurement.

```
hourly link load, Jan-Dec 2026 (capacity model, 34 links x 2 directions)
        ↓
Prophet per link direction → hourly forecast Jan-Mar 2027, 95% band
        ↓
10 live events routed access node → N4 on A and B (ST 2022-7)
        ↓
forecast + events per link → peak in event hours vs the 80% target
```

## Result

| | Forecast only | With the 10 events |
|---|---|---|
| Links at or above 80% during event hours | N8–N12 Dallas–St. Louis (83.3%) | **N8–N12 (84.7%), N7–N10 Denver–Kansas City (80.9%)** |
| Next closest | N5–N8 Phoenix–Dallas 77.6% | N5–N8 79.1% |
| Links at or above 90% (content TE cap), full build | none | none |

- **The events are small next to the backbone.** One event is 0.9–1.48 Gb/s,
  so it adds at most **1.5 points** to a 100G link. 20 of the 34 links carry
  some event traffic.
- **The 4 access nodes all land on the hot corridor.** Dallas's A path is
  N8–N12–N4, and Los Angeles's A path runs Phoenix–Dallas–St. Louis, so the
  three links that were already busiest in the capacity model (N8–N12, N7–N10,
  N5–N8) carry event traffic. That is what pushes **N7–N10 over 80%**
  (event 5, Los Angeles, Tue 12 Jan) and takes N8–N12 to 84.7%.
- **Full build barely changes it.** Lighting all 15 remote TX slots adds
  another 0.1–0.3 points.
- **The forecast error is bigger than the events.** Prophet's backtest MAE is
  2.2–4.4 points per link (hourly), against an event add of 1.5 points. On the
  busiest links the event load fits inside the MAE headroom only if that
  headroom is about 4G, not the 2G used in [20node-mae](../20node-mae/).

![Topology load, forecast only vs with events](event_load_map.png)

Peak load on every link during its event hours, without (left) and with
(right) the 10 events. Single map with events only:
[event_peak_map.png](event_peak_map.png).

## Access nodes and event paths

| Access node | Remotes (events) | A path | B path |
|---|---|---|---|
| N3 Los Angeles | Remote 4 (5) | N3–N5–N8–N12–N4, 42.1 ms RTT | N3–N2–N6–N7–N10–N11–N4, 54.2 ms |
| N8 Dallas | Remote 2 (2, 7), Remote 5 (8) | N8–N12–N4, 16.6 ms | N8–N9–N10–N11–N4, 33.6 ms |
| N14 Atlanta | Remote 1 (1), Remote 6 (9) | N14–N13–N4, 12.6 ms | N14–N17–N15–N4, 23.6 ms |
| N18 New York | Remote 3 (3, 4, 6, 10) | N18–N19–N15–N4, 21.5 ms | N18–N17–N14–N13–N4, 27.8 ms |

Picked as four large sports metros spread across the backbone, none of them a
data center. A and B are the node- and link-disjoint pair with the lowest
total latency that transits no other data center (same method as
[20node-latency-analysis](../20node-latency-analysis/)).

![Event paths and added load](event_paths_map.png)

## Events

| # | Forecast date (orig.) | Remote | Access node | Needed Mb/s | Full build |
|---|---|---|---|--:|--:|
| 1 | Thu 7 Jan (Thu 11/5) | Remote 1 | N14 Atlanta | 1,360 | 1,600 |
| 2 | Fri 8 Jan (Fri 11/6) | Remote 2 | N8 Dallas | 1,360 | 1,600 |
| 3 | Sat 9 Jan (Sat 11/7) | Remote 3 | N18 New York | 900 | 1,100 |
| 4 | Sun 10 Jan (Sun 11/8) | Remote 3 | N18 New York | 900 | 1,100 |
| 5 | Tue 12 Jan (Tue 11/10) | Remote 4 | N3 Los Angeles | 1,480 | 1,600 |
| 6 | Wed 13 Jan (Wed 11/11) | Remote 3 | N18 New York | 1,400 | 1,600 |
| 7 | Wed 13 Jan (Wed 11/11) | Remote 2 | N8 Dallas | 1,360 | 1,600 |
| 8 | Fri 15 Jan (Fri 11/13) | Remote 5 | N8 Dallas | 1,360 | 1,600 |
| 9 | Sat 16 Jan (Sat 11/14) | Remote 6 | N14 Atlanta | 900 | 1,100 |
| 10 | Sun 17 Jan (Sun 11/15) | Remote 3 | N18 New York | 1,400 | 1,600 |

All 19:00–23:00 ET. Events 6 and 7 overlap (New York and Dallas, 2.76 Gb/s
into Chicago). Needed and full-build Mb/s are from the demand-forecast table.

## Forecast on the busiest event links

![Hourly forecast](event_forecast_hourly.png)

Blue is Prophet's hourly forecast with its 95% band, orange is forecast plus
events, shaded bars are the event windows. The events sit inside the band on
every link. The 80% crossings come from the upper edge of the band, which is
what capacity is planned on.

![Per-link impact](event_link_impact.png)

Where an event flows in the link's lighter direction (for example
Los Angeles → Phoenix on N3–N5), the busier direction's peak does not move.

## Assumptions

- **E1.** Every event is 4 hours, 19:00–23:00 US Eastern, on top of the
  evening peak already in the capacity model.
- **E2.** The 10 events keep their November 2026 weekdays and are replayed
  7–17 Jan 2027, inside the forecast window (`SHIFT`).
- **E3.** Remotes map to 4 access nodes as in the table. The Prod Hub is
  N4 Chicago.
- **E4.** Event video is hitless (ST 2022-7): venue → hub at "needed" Mb/s on
  A and on B, and 80 Mb/s of returns hub → venue on A and on B.
- **E5.** Event load is fixed. Content jobs could wait for it (the capacity
  model's content TE caps total at 90%), but the forecast does not move them.
- **F1.** Prophet per link direction (68 series), hourly, daily + weekly
  seasonality, no yearly (one year of history), 95% interval, seeded.
  Planning load = 95% upper bound.
- **F2.** Backtest: fit Jan–Oct 2026, forecast Nov–Dec 2026, MAE of the
  hourly forecast.

## Run

```bash
pip install prophet networkx matplotlib pyshp numpy scipy pandas
python 20node-event-forecast/event_forecast.py
```

Takes about 2 minutes. Settings at the top of the script: `HUB`, `ACCESS`,
`EVENT_START_ET`, `EVENT_HOURS`, `SHIFT`, `TARGET`, `HORIZON_DAYS`.
