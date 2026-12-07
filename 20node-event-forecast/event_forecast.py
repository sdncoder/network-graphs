"""
20-node backbone: Prophet forecast with 10 live events added.

Takes the hourly link load from ../20node-capacity-analysis (simulated
Jan-Dec 2026), fits a Prophet model to every link direction, forecasts
Jan-Mar 2027, then adds the 10 live events from sdncoder/network-models
demand-forecast on top and shows what they do to each link.

Event data (demand-forecast/README.md, "Ten events at a glance"): needed and
full-build Mbps per event, venue -> Prod Hub, 40 Mb/s per camera stream, two
program returns (80 Mb/s) back to the venue.

Assumptions
  E1. Every event runs 4 hours, 19:00-23:00 US Eastern (prime time, on top of
      the evening peak the capacity model already has).
  E2. The 10 events keep their weekday pattern (Thu 11/5 ... Sun 11/15) and are
      replayed in the forecast window, Thu 7 Jan to Sun 17 Jan 2027.
  E3. Venues enter the backbone at 4 access nodes (Remote -> node below). The
      Prod Hub is the N4 Chicago data center.
  E4. Event video is sent hitlessly (ST 2022-7) on a node- and link-disjoint
      A/B pair, lowest total latency, that transits no other data center:
      venue -> hub on A and on B, returns hub -> venue on A and on B.
  E5. Event load is "needed" Mbps (EPL data + assigned streams). The "full
      build" case (all 15 remote TX slots lit) is reported as a sensitivity.
  F1. Prophet per link direction, hourly, daily + weekly seasonality, no
      yearly (one year of history), 95% interval. Planning load = yhat_upper.
  F2. Backtest: fit Jan-Oct 2026, forecast Nov-Dec 2026, MAE of hourly yhat.
"""
import csv
import importlib.util
import logging
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import networkx as nx
import numpy as np
import pandas as pd

logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
logging.getLogger("prophet").setLevel(logging.WARNING)
from prophet import Prophet  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
_CA = os.path.join(os.path.dirname(HERE), "20node-capacity-analysis", "capacity_analysis.py")
_spec = importlib.util.spec_from_file_location("capacity_analysis", _CA)
ca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ca)
lat = ca.lat
SITES, DCS = ca.SITES, ca.DCS

HUB = "N4"                                      # E3: Prod Hub = Chicago DC
ACCESS = {"Remote 1": "N14", "Remote 6": "N14",  # Atlanta
          "Remote 2": "N8", "Remote 5": "N8",    # Dallas
          "Remote 3": "N18",                     # New York
          "Remote 4": "N3"}                      # Los Angeles
ACCESS_NODES = ["N3", "N8", "N14", "N18"]
RETURN_MBPS = 80
EVENT_START_ET, EVENT_HOURS = 19, 4             # E1
UTC_OFFSET = 5                                  # Eastern standard time
TARGET, CAP = 80.0, 90.0                        # MAE target and content-TE total cap
HORIZON_DAYS = 90
FC_START = pd.Timestamp("2027-01-01")

# demand-forecast README table: (n, original date, weekday, remote, needed, full build)
EVENTS = [
    (1, "2026-11-05", "Remote 1", 1360, 1600),
    (2, "2026-11-06", "Remote 2", 1360, 1600),
    (3, "2026-11-07", "Remote 3", 900, 1100),
    (4, "2026-11-08", "Remote 3", 900, 1100),
    (5, "2026-11-10", "Remote 4", 1480, 1600),
    (6, "2026-11-11", "Remote 3", 1400, 1600),
    (7, "2026-11-11", "Remote 2", 1360, 1600),
    (8, "2026-11-13", "Remote 5", 1360, 1600),
    (9, "2026-11-14", "Remote 6", 900, 1100),
    (10, "2026-11-15", "Remote 3", 1400, 1600),
]
SHIFT = pd.Timestamp("2027-01-07") - pd.Timestamp("2026-11-05")   # E2: 9 weeks, weekdays kept

BLUE, ORANGE, RED, GRAY = "#257de0", "#f47230", "#d0342c", "#b9b9b4"
INK, INK2 = ca.INK, ca.INK2


# ================================================================ events
def event_paths(g):
    """E4: A/B pair access node -> hub, avoiding the other DCs."""
    avoid = [d for d in DCS if d != HUB]
    out = {}
    for n in ACCESS_NODES:
        a, b = lat.disjoint_pair(g, n, HUB, avoid)
        assert lat.is_diverse(a, b)
        out[n] = (a, b)
    return out


def event_table():
    rows = []
    for n, d, remote, need, full in EVENTS:
        day = pd.Timestamp(d) + SHIFT
        start = day + pd.Timedelta(hours=EVENT_START_ET + UTC_OFFSET)   # UTC
        rows.append(dict(n=n, orig=pd.Timestamp(d), day=day, start=start,
                         end=start + pd.Timedelta(hours=EVENT_HOURS), remote=remote,
                         node=ACCESS[remote], need=need, full=full))
    return rows


def event_overlay(links, idx, paths, events, ds, key="need"):
    """Event Gb/s per directed link and forecast hour."""
    load = np.zeros((2 * len(links), len(ds)))
    hours = pd.DatetimeIndex(ds)
    for ev in events:
        on = (hours >= ev["start"]) & (hours < ev["end"])
        for p in paths[ev["node"]]:
            for x, y in zip(p, p[1:]):
                load[idx[(x, y)], on] += ev[key] / 1000          # venue -> hub
                load[idx[(y, x)], on] += RETURN_MBPS / 1000       # hub -> venue
    return load


# ================================================================ forecast
def fit_predict(y, ds_hist, periods):
    m = Prophet(yearly_seasonality=False, weekly_seasonality=True, daily_seasonality=True,
                interval_width=0.95, uncertainty_samples=300)
    np.random.seed(ca.SEED)                     # yhat_upper is sampled; keep runs repeatable
    m.fit(pd.DataFrame(dict(ds=ds_hist, y=y)))
    f = m.predict(m.make_future_dataframe(periods=periods, freq="h", include_history=False))
    return f["yhat"].to_numpy(), f["yhat_upper"].to_numpy(), f["ds"].to_numpy()


def forecast_all(hist_pct, ds_hist):
    n = hist_pct.shape[0]
    yhat = np.zeros((n, HORIZON_DAYS * 24))
    upper = np.zeros_like(yhat)
    for r in range(n):
        yhat[r], upper[r], ds = fit_predict(hist_pct[r], ds_hist, HORIZON_DAYS * 24)
    return yhat, upper, ds


def backtest(hist_pct, ds_hist, rows):
    """F2: fit Jan-Oct, forecast Nov-Dec, MAE (percentage points) per row."""
    cut = int(np.searchsorted(ds_hist, np.datetime64("2026-11-01T00")))
    mae = {}
    for r in rows:
        yh, _, _ = fit_predict(hist_pct[r, :cut], ds_hist[:cut], len(ds_hist) - cut)
        mae[r] = float(np.mean(np.abs(yh - hist_pct[r, cut:])))
    return mae


# ================================================================ summary
def busier(arr, i):
    return np.maximum(arr[2 * i], arr[2 * i + 1])


def summarize(links, idx, hist_pct, yhat, upper, ev_need, ev_full, ds, events):
    hours = pd.DatetimeIndex(ds)
    win = np.zeros(len(ds), bool)
    for ev in events:
        win |= (hours >= ev["start"]) & (hours < ev["end"])
    jan = hours < pd.Timestamp("2027-02-01")
    dec = ca.MONTH_OF == 11
    rows = []
    for i, (u, v) in enumerate(links):
        ev_pct = busier(ev_need, i) / ca.LINK_GBPS * 100
        evf_pct = busier(ev_full, i) / ca.LINK_GBPS * 100
        base_up = busier(upper, i)
        base_hat = busier(yhat, i)
        with_up = np.maximum(upper[2 * i] + ev_need[2 * i] / ca.LINK_GBPS * 100,
                             upper[2 * i + 1] + ev_need[2 * i + 1] / ca.LINK_GBPS * 100)
        with_full = np.maximum(upper[2 * i] + ev_full[2 * i] / ca.LINK_GBPS * 100,
                               upper[2 * i + 1] + ev_full[2 * i + 1] / ca.LINK_GBPS * 100)
        carry = win & ((ev_need[2 * i] > 0) | (ev_need[2 * i + 1] > 0))
        sel = carry if carry.any() else win        # hours this link carries events
        rows.append(dict(
            link=f"{u}-{v}", a=SITES[u], b=SITES[v], i=i, ev_hours=int(carry.sum()),
            dec_p95=max(np.percentile(hist_pct[2 * i, dec], 95), np.percentile(hist_pct[2 * i + 1, dec], 95)),
            jan_p95=float(np.percentile(base_hat[jan], 95)),
            jan_p95_up=float(np.percentile(base_up[jan], 95)),
            ev_gbps=float(ev_pct.max()),
            ev_full_gbps=float(evf_pct.max()),
            win_base=float(base_up[sel].max()),
            win_with=float(with_up[sel].max()),
            win_full=float(with_full[sel].max()),
            jan_p95_with=float(np.percentile(with_up[jan], 95)),
        ))
    return rows, win


# ================================================================ drawing
def setup_map(g, title):
    fig, ax = plt.subplots(figsize=(13, 8))
    lat.setup_ax(ax)
    ax.set_title(title, fontsize=12)
    return fig, ax


def draw_event_map(g, links, paths, rows, path):
    pos = nx.get_node_attributes(g, "pos")
    fig, ax = setup_map(g, "Live events: 4 access nodes to the N4 Chicago Prod Hub, "
                           "A/B diverse paths and added load per link")
    nx.draw_networkx_edges(g, pos, edgelist=links, edge_color=GRAY, width=2.0, ax=ax)
    on = {}
    for n, (a, b) in paths.items():
        for p in (a, b):
            for e in zip(p, p[1:]):
                on[frozenset(e)] = True
    used = [e for e in links if frozenset(e) in on]
    nx.draw_networkx_edges(g, pos, edgelist=used, edge_color=ORANGE, width=4.2, ax=ax)
    lat.draw_nodes(g, ax, pos, highlight=ACCESS_NODES)
    for r in rows:
        if r["ev_gbps"] <= 0:
            continue
        u, v = r["link"].split("-")
        f = ca.LABEL_POS.get((u, v), 0.5)
        (x0, y0), (x1, y1) = pos[u], pos[v]
        ax.text(x0 + f * (x1 - x0), y0 + f * (y1 - y0), f"+{r['ev_gbps']:.2f}G", fontsize=7.5,
                color=INK, ha="center", va="center", zorder=6,
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="#bbbbbb", lw=0.5))
    ax.legend(handles=[Line2D([], [], color=ORANGE, lw=4.2, label="Carries event video (A or B)"),
                       Line2D([], [], color=GRAY, lw=2, label="No event traffic")],
              loc="lower left", fontsize=8, frameon=True, edgecolor="#cccccc")
    ax.text(0.99, 0.99, "Labels: peak event Gb/s added, busier direction\n"
            "Access nodes: N3 Los Angeles, N8 Dallas, N14 Atlanta, N18 New York",
            transform=ax.transAxes, ha="right", va="top", fontsize=8, color=INK2)
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_peak_map(g, links, rows, path):
    pos = nx.get_node_attributes(g, "pos")
    fig, ax = setup_map(g, "Forecast peak load during event hours, with events "
                           "(Prophet 95% upper + event load, busier direction)")
    for r in rows:
        u, v = r["link"].split("-")
        nx.draw_networkx_edges(g, pos, edgelist=[(u, v)], edge_color=ca.load_color(r["win_with"]),
                               width=4.2, ax=ax)
    lat.draw_nodes(g, ax, pos, highlight=ACCESS_NODES)
    for r in rows:
        u, v = r["link"].split("-")
        f = ca.LABEL_POS.get((u, v), 0.5)
        (x0, y0), (x1, y1) = pos[u], pos[v]
        hot = r["win_with"] >= TARGET
        lab = f"{r['win_with']:.1f}%" if r["win_with"] >= 75 else f"{r['win_with']:.0f}%"
        ax.text(x0 + f * (x1 - x0), y0 + f * (y1 - y0), lab, fontsize=7.5,
                color=RED if hot else INK, fontweight="bold" if hot else "normal",
                ha="center", va="center", zorder=6,
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white",
                          edgecolor=RED if hot else "#bbbbbb", lw=0.8 if hot else 0.5))
    ca.bin_legend(ax)
    ax.text(0.99, 0.99, f"Red label: at or above the {TARGET:.0f}% target",
            transform=ax.transAxes, ha="right", va="top", fontsize=8, color=INK2)
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_load_compare(g, links, rows, path):
    """Topology load drawing: forecast only (left) vs with the 10 events (right)."""
    pos = nx.get_node_attributes(g, "pos")
    fig, axes = plt.subplots(1, 2, figsize=(22, 7.6))
    for ax, key, title in ((axes[0], "win_base", "Forecast only"),
                           (axes[1], "win_with", "Forecast + 10 live events")):
        lat.setup_ax(ax)
        for r in rows:
            u, v = r["link"].split("-")
            nx.draw_networkx_edges(g, pos, edgelist=[(u, v)], edge_color=ca.load_color(r[key]),
                                   width=4.2, ax=ax)
        lat.draw_nodes(g, ax, pos, highlight=ACCESS_NODES)
        for r in rows:
            u, v = r["link"].split("-")
            f = ca.LABEL_POS.get((u, v), 0.5)
            (x0, y0), (x1, y1) = pos[u], pos[v]
            x = r[key]
            hot = x >= TARGET
            lab = f"{x:.1f}%" if x >= 75 else f"{x:.0f}%"
            ax.text(x0 + f * (x1 - x0), y0 + f * (y1 - y0), lab, fontsize=7.5,
                    color=RED if hot else INK, fontweight="bold" if hot else "normal",
                    ha="center", va="center", zorder=6,
                    bbox=dict(boxstyle="round,pad=0.15", facecolor="white",
                              edgecolor=RED if hot else "#bbbbbb", lw=0.8 if hot else 0.5))
        ca.bin_legend(ax)
        ax.set_title(title, fontsize=13)
    fig.suptitle("20-Node 100G Backbone: forecast peak link load during event hours, 7-17 Jan 2027 "
                 "(Prophet 95% upper, busier direction; red = at or above 80%)", fontsize=13)
    fig.tight_layout()
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_links(links, idx, hist_pct, yhat, upper, ev_need, ds, events, pick, path):
    """Hourly history (last 3 weeks), forecast band and forecast + events for chosen links."""
    et = pd.Timedelta(hours=UTC_OFFSET)
    hours = pd.DatetimeIndex(ds) - et                 # plot in US Eastern
    lo, hi = pd.Timestamp("2027-01-05"), pd.Timestamp("2027-01-19")
    sel = (hours >= lo) & (hours < hi)
    fig, axes = plt.subplots(len(pick), 1, figsize=(13, 2.7 * len(pick)), sharex=True)
    for ax, (u, v) in zip(axes, pick):
        i = links.index((u, v))
        # direction that carries the most event traffic
        r = 2 * i if ev_need[2 * i].max() >= ev_need[2 * i + 1].max() else 2 * i + 1
        x = hours[sel]
        ax.fill_between(x, yhat[r, sel], upper[r, sel], color=BLUE, alpha=0.18, lw=0,
                        label="Prophet 95% band")
        ax.plot(x, yhat[r, sel], color=BLUE, lw=1.2, label="Prophet forecast")
        ax.plot(x, yhat[r, sel] + ev_need[r, sel] / ca.LINK_GBPS * 100, color=ORANGE, lw=1.4,
                label="Forecast + live events")
        ax.plot(x, yhat[r, sel], color=BLUE, lw=1.2)
        for ev in events:
            if lo <= ev["start"] - et < hi:
                ax.axvspan(ev["start"] - et, ev["end"] - et, color="#f9d9c6", alpha=0.6, lw=0)
        ax.axhline(TARGET, color=RED, lw=1, ls="-", alpha=0.8)
        ax.text(x[-1], TARGET + 0.6, f"{TARGET:.0f}% target", ha="right", va="bottom",
                fontsize=8, color=RED)
        names = [k for k, n in idx.items() if n == r][0]
        ax.set_title(f"{names[0]} {SITES[names[0]]} → {names[1]} {SITES[names[1]]}",
                     fontsize=10, loc="left")
        ax.set_ylabel("% of 100G")
        top = max(upper[r, sel].max(), TARGET) + 4
        ax.set_ylim(max(0, yhat[r, sel].min() - 8), top)
        ax.grid(axis="y", color="#e9e9e6", lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[-1].xaxis.set_major_locator(mdates.DayLocator())
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%a\n%-d Jan"))
    axes[-1].tick_params(axis="x", labelsize=8)
    handles, labels = axes[0].get_legend_handles_labels()
    handles.append(Patch(facecolor="#f9d9c6", label="Event window (4 h)"))
    axes[0].legend(handles=handles, loc="upper left", fontsize=8, ncol=4, frameon=False)
    fig.suptitle("Hourly forecast, 5-18 Jan 2027 (US Eastern), on the busiest links that carry event traffic",
                 fontsize=12, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_bars(rows, path):
    rows = sorted([r for r in rows if r["ev_gbps"] > 0], key=lambda r: -r["win_with"])
    fig, ax = plt.subplots(figsize=(11, 0.42 * len(rows) + 1.6))
    y = np.arange(len(rows))[::-1]
    base = [r["win_base"] for r in rows]
    add = [r["win_with"] - r["win_base"] for r in rows]
    full = [r["win_full"] - r["win_with"] for r in rows]
    ax.barh(y, base, color=BLUE, label="Forecast (95% upper), peak hour while the link carries events")
    ax.barh(y, add, left=base, color=ORANGE, label="+ live events (needed)")
    ax.barh(y, full, left=[b + a for b, a in zip(base, add)], color="#f9b48f",
            label="+ full build (all 15 TX slots)")
    for yy, r in zip(y, rows):
        ax.text(r["win_full"] + 0.6, yy, f"{r['win_with']:.1f}%", va="center", fontsize=8, color=INK)
    ax.axvline(TARGET, color=RED, lw=1)
    ax.text(TARGET + 0.3, y[0] + 0.6, f"{TARGET:.0f}% target", color=RED, fontsize=8)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r['link']}  {r['a']}–{r['b']}" for r in rows], fontsize=8)
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of 100G, busier direction")
    ax.set_title("Links that carry event traffic: forecast peak during their event hours",
                 fontsize=12, loc="left")
    ax.legend(loc="lower right", fontsize=8, frameon=False)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ================================================================ report
def fmt(p):
    return " - ".join(p)


def write_report(g, paths, events, rows, mae, ev_need, ds, win):
    L = ["20-Node Backbone: Prophet Forecast with 10 Live Events (simulated history Jan-Dec 2026)",
         "=" * 86, "",
         "History: hourly link load from ../20node-capacity-analysis (video + content, both directions).",
         f"Forecast: Prophet per link direction, {FC_START:%d %b %Y} + {HORIZON_DAYS} days, hourly, "
         "daily + weekly seasonality, 95% interval.",
         f"Events: sdncoder/network-models demand-forecast, 4 h each, {EVENT_START_ET}:00-"
         f"{EVENT_START_ET + EVENT_HOURS}:00 ET, replayed 7-17 Jan 2027 (same weekdays).",
         f"Prod Hub: {HUB} {SITES[HUB]}. Access nodes: "
         + ", ".join(f"{n} {SITES[n]}" for n in ACCESS_NODES), ""]
    L.append("Event A/B paths (node- and link-disjoint, no other DC, ST 2022-7)")
    for n, (a, b) in paths.items():
        L.append(f"  {n} {SITES[n]:<12} A {lat.path_ms(g, a) * 2:5.1f} ms RTT  {fmt(a)}")
        L.append(f"  {'':<16} B {lat.path_ms(g, b) * 2:5.1f} ms RTT  {fmt(b)}")
    L += ["", "Events (Mb/s venue -> hub, plus 80 Mb/s returns)"]
    for ev in events:
        L.append(f"  {ev['n']:>2}  {ev['day']:%a %d %b %Y}  {EVENT_START_ET}:00-"
                 f"{EVENT_START_ET + EVENT_HOURS}:00 ET  (orig {ev['orig']:%a %m/%d})  "
                 f"{ev['remote']:<9} -> {ev['node']:<4} {SITES[ev['node']]:<12} "
                 f"needed {ev['need']:>5}  full {ev['full']:>5}")
    tot = ev_need.sum(axis=0)
    L += ["", f"Event hours in window: {int(win.sum())}. "
          f"Overlap: Wed 13 Jan events 6 (N18) + 7 (N8) run together."]
    L += ["", "Per link (busier direction, % of 100G). Dec p95 = capacity model; Jan p95 = Prophet;",
          "window = peak hour while the link carries event traffic (all 10 windows if it carries none);",
          "upper = Prophet 95% upper bound; +events / +full = same hours with needed / full-build event load.",
          f"{'link':<8} {'a - b':<30} {'Dec p95':>7} {'Jan p95':>7} {'Jan up':>7} "
          f"{'ev Gb/s':>7} {'win up':>7} {'+events':>7} {'+full':>7} {'MAE':>5}"]
    for r in sorted(rows, key=lambda r: -r["win_with"]):
        m = max(mae.get(2 * r["i"], 0), mae.get(2 * r["i"] + 1, 0))
        flag = "  >= target" if r["win_with"] >= TARGET else ""
        L.append(f"{r['link']:<8} {r['a'] + ' - ' + r['b']:<30} {r['dec_p95']:7.1f} {r['jan_p95']:7.1f} "
                 f"{r['jan_p95_up']:7.1f} {r['ev_gbps']:7.2f} {r['win_base']:7.1f} {r['win_with']:7.1f} "
                 f"{r['win_full']:7.1f} {m:5.2f}{flag}")
    ev_rows = [r for r in rows if r["ev_gbps"] > 0]
    L += ["", f"Links carrying event traffic: {len(ev_rows)} of {len(rows)}.",
          f"Largest event add on one link: {max(r['ev_gbps'] for r in rows):.2f} Gb/s.",
          f"Links at or above {TARGET:.0f}% in an event window, forecast only: "
          + (", ".join(r["link"] for r in rows if r["win_base"] >= TARGET) or "none"),
          f"Links at or above {TARGET:.0f}% in an event window, with events: "
          + (", ".join(r["link"] for r in rows if r["win_with"] >= TARGET) or "none"),
          f"Links at or above {CAP:.0f}% (content TE cap) with full build: "
          + (", ".join(r["link"] for r in rows if r["win_full"] >= CAP) or "none")]
    maes = [v for v in mae.values()]
    L.append(f"Backtest MAE (fit Jan-Oct, forecast Nov-Dec 2026, hourly yhat): "
             f"median {np.median(maes):.2f} pts, max {max(maes):.2f} pts over {len(maes)} link directions.")
    return L


def write_csv(rows, mae, path):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["link", "a_end", "b_end", "dec2026_p95_pct", "jan2027_p95_pct", "jan2027_p95_upper_pct",
                    "event_gbps_peak", "event_full_gbps_peak", "event_window_peak_forecast_pct",
                    "event_window_peak_with_events_pct", "event_window_peak_full_build_pct",
                    "backtest_mae_pts"])
        for r in rows:
            m = max(mae.get(2 * r["i"], 0), mae.get(2 * r["i"] + 1, 0))
            w.writerow([r["link"], r["a"], r["b"], f"{r['dec_p95']:.2f}", f"{r['jan_p95']:.2f}",
                        f"{r['jan_p95_up']:.2f}", f"{r['ev_gbps']:.3f}", f"{r['ev_full_gbps']:.3f}",
                        f"{r['win_base']:.2f}", f"{r['win_with']:.2f}", f"{r['win_full']:.2f}", f"{m:.2f}"])


def main():
    R = ca.run()
    g, links, idx = R["g"], R["links"], R["idx"]
    hist_pct = (R["video"] + R["content"]) / ca.LINK_GBPS * 100
    ds_hist = ca.HOURS.astype("datetime64[ns]")
    paths = event_paths(g)
    events = event_table()
    yhat, upper, ds = forecast_all(hist_pct, ds_hist)
    ev_need = event_overlay(links, idx, paths, events, ds, "need")
    ev_full = event_overlay(links, idx, paths, events, ds, "full")
    rows, win = summarize(links, idx, hist_pct, yhat, upper, ev_need, ev_full, ds, events)
    mae = backtest(hist_pct, ds_hist, range(hist_pct.shape[0]))
    L = write_report(g, paths, events, rows, mae, ev_need, ds, win)
    text = "\n".join(L)
    print(text)
    with open(os.path.join(HERE, "report.txt"), "w") as f:
        f.write(text + "\n")
    write_csv(rows, mae, os.path.join(HERE, "event_forecast.csv"))
    draw_event_map(g, links, paths, rows, os.path.join(HERE, "event_paths_map.png"))
    draw_peak_map(g, links, rows, os.path.join(HERE, "event_peak_map.png"))
    draw_load_compare(g, links, rows, os.path.join(HERE, "event_load_map.png"))
    draw_bars(rows, os.path.join(HERE, "event_link_impact.png"))
    hot = sorted([r for r in rows if r["ev_gbps"] > 0], key=lambda r: -r["win_with"])[:4]
    pick = [tuple(r["link"].split("-")) for r in hot]
    draw_links(links, idx, hist_pct, yhat, upper, ev_need, ds, events, pick,
               os.path.join(HERE, "event_forecast_hourly.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
