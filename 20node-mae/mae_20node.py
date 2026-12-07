"""
mae_20node.py - per-link MAE capacity analysis of the 20-node backbone

Takes the link load from ../20node-capacity-analysis (December 2026 total p95,
video + content, busier direction) and runs every link through mae_analysis()
from sdncoder/capacity (mae-capacity/mae_analysis.py, vendored here unchanged):

  trigger  = capacity x target util - MAE
  headroom = trigger - current P95
  weeks to trigger = headroom / weekly growth
  order in = weeks to trigger - lead time

Writes links.csv (mae_analysis.py topology format), mae_results.csv, report.txt,
mae_map.png, mae_headroom.png and graphs/<link>.png for every link not OK.

Run:  python 20node-mae/mae_20node.py
"""
import contextlib
import csv
import importlib.util
import io
import os
from datetime import date, timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import networkx as nx
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mae = _load("mae_analysis", os.path.join(HERE, "mae_analysis.py"))
lat = _load("latency_analysis", os.path.join(ROOT, "20node-latency-analysis", "latency_analysis.py"))
SITES, DCS = lat.base.SITES, lat.base.DCS

# ---------------------------------------------------------------- inputs (Cliff, 2026-12-07)
LOAD_CSV = os.path.join(ROOT, "20node-capacity-analysis", "link_load_monthly.csv")
LOAD_MONTH = "2026-12"          # current load = latest month of the capacity model
CIRCUIT_G = 100
TARGET_UTIL = 80                # %
MAE_G = 2.0                     # Gbps
SLOPE_2WK_G = 0.3               # Gbps every 2 weeks, every link
LEAD_WKS = 12
TODAY = date(2026, 12, 7)       # analysis date (mae_analysis prints dates from date.today())

STATUS = [  # (prefix in mae_analysis status, short name, color)
    ("OVER TRIGGER", "Over trigger", "#dc3c3d"),
    ("LATE", "Late", "#f18a59"),
    ("ORDER NOW", "Order now", "#fbb315"),
    ("OK", "OK", "#0aac23"),
]
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def short(status):
    return next(s for p, s, _ in STATUS if status.startswith(p))


def color(status):
    return next(c for p, _, c in STATUS if status.startswith(p))


# ---------------------------------------------------------------- data
def read_load():
    rows = {}
    trend = {}
    with open(LOAD_CSV, newline="") as f:
        for r in csv.DictReader(f):
            trend.setdefault(r["link"], []).append(float(r["total_p95_pct"]))
            if r["month"] == LOAD_MONTH:
                rows[r["link"]] = r
    return rows, trend


def write_links_csv(rows, path):
    """Input file in mae_analysis.py's topology format (python3 mae_analysis.py topology links.csv)."""
    cols = ["a", "z", "links", "bw", "target_util", "current_util", "mae_g", "slope_2wk_g",
            "lead_time_wks"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for name, r in rows.items():
            a, z = name.split("-")
            w.writerow(dict(a=a, z=z, links=1, bw=f"{CIRCUIT_G}G", target_util=TARGET_UTIL,
                            current_util=r["total_p95_pct"], mae_g=MAE_G,
                            slope_2wk_g=SLOPE_2WK_G, lead_time_wks=LEAD_WKS))


def analyze(rows, trend):
    out = []
    for name, r in rows.items():
        res = mae.mae_analysis(name, CIRCUIT_G, TARGET_UTIL, float(r["total_p95_pct"]), MAE_G,
                               SLOPE_2WK_G, LEAD_WKS)
        res["metros"] = f"{r['a_end']} - {r['b_end']}"
        res["video"] = float(r["video_p95_pct"]) > 0
        res["video_g"] = float(r["video_p95_pct"])
        res["content_g"] = float(r["content_p95_pct"])
        # sensitivity only: the capacity model's own 6-month trend, G per 2 weeks
        last6 = trend[name][-6:]
        res["model_slope_2wk"] = float(np.polyfit(range(6), last6, 1)[0]) * 12 / 26
        out.append(res)
    return sorted(out, key=lambda x: (x["order_in"], -x["current"]))


# ---------------------------------------------------------------- text
def when(weeks):
    if weeks == float("inf"):
        return "never"
    if weeks <= 0:
        return "now" if weeks == 0 else f"{-weeks:.0f} wks ago"
    return f"{TODAY + timedelta(weeks=weeks):%b %d, %Y}"


def sens_weeks(r):
    s = r["model_slope_2wk"] / 2
    if r["headroom"] <= 0:
        return 0.0
    return float("inf") if s <= 0 else r["headroom"] / s


def report(results):
    L = []
    L.append("20-Node Backbone: Per-Link MAE Capacity Analysis")
    L.append("=" * 48)
    L.append(f"Load: ../20node-capacity-analysis, {LOAD_MONTH} total p95 (video + content, busier "
             f"direction), simulated")
    L.append(f"Method: mae_analysis.py (sdncoder/capacity mae-capacity), analysis date {TODAY:%b %d, %Y}")
    L.append(f"Inputs, every link: circuit {CIRCUIT_G}G, target {TARGET_UTIL}%, MAE {MAE_G:g}G, "
             f"growth {SLOPE_2WK_G:g}G every 2 weeks, lead time {LEAD_WKS} wks")
    trig = CIRCUIT_G * TARGET_UTIL / 100 - MAE_G
    L.append(f"Trigger = {CIRCUIT_G}G x {TARGET_UTIL}% - {MAE_G:g}G = {trig:g}G.  "
             f"Headroom at which ordering is due now = lead time x growth = "
             f"{LEAD_WKS * SLOPE_2WK_G / 2:g}G")
    L.append("")
    counts = {s: sum(short(r["status"]) == s for r in results) for _, s, _ in STATUS}
    L.append("Status: " + ", ".join(f"{s} {n}" for s, n in counts.items()))
    L.append("")
    hdr = (f"{'Link':<8} {'Metros':<28} {'Video':>5} {'Now':>6} {'Trig':>6} {'Room':>6} "
           f"{'Trigger in':>14} {'Order by':>14}  Status")
    L.append(hdr)
    L.append("-" * len(hdr))
    for r in results:
        wks = "never" if r["wks_to_trigger"] == float("inf") else f"{r['wks_to_trigger']:.0f} wks"
        L.append(f"{r['name']:<8} {r['metros']:<28} {'yes' if r['video'] else '':>5} "
                 f"{r['current']:>5.1f}G {r['trigger']:>5.1f}G {r['headroom']:>+5.1f}G "
                 f"{wks:>14} {when(r['order_in']):>14}  {r['status']}")
    L.append("")
    L.append("Sensitivity (information only): weeks to trigger if each link instead grows at the")
    L.append("capacity model's own Jul-Dec trend")
    L.append(f"{'Link':<8} {'Model trend':>12} {'Wks @0.3G':>10} {'Wks @trend':>11}")
    for r in results:
        if r["video"]:
            a = r["wks_to_trigger"]
            b = sens_weeks(r)
            L.append(f"{r['name']:<8} {r['model_slope_2wk']:>8.2f}G/2wk {a:>10.0f} {b:>11.0f}")
    L.append("  (content-only links: model trend 0.0-0.2G/2wk, all keep > 5 years to trigger)")
    L.append("")
    L.append("Headroom ladders, links not OK (mae_analysis.py report)")
    for r in results:
        if not r["status"].startswith("OK"):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                mae.report(r)
            L.append(buf.getvalue().rstrip())
    return "\n".join(L)


def write_results_csv(results, path):
    cols = ["link", "metros", "carries_video", "video_p95_g", "content_p95_g", "current_p95_g",
            "target_g", "mae_g", "trigger_g", "headroom_g", "slope_2wk_g", "lead_time_wks",
            "wks_to_trigger", "order_in_wks", "order_by", "breakeven_2wk_g", "status"]
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in results:
            w.writerow([r["name"], r["metros"], int(r["video"]), f"{r['video_g']:.2f}",
                        f"{r['content_g']:.2f}", f"{r['current']:.2f}", r["target"], r["mae"],
                        r["trigger"], f"{r['headroom']:.2f}", r["slope_2wk"], r["lead"],
                        f"{r['wks_to_trigger']:.1f}", f"{r['order_in']:.1f}", when(r["order_in"]),
                        f"{r['breakeven_2wk']:.2f}", r["status"]])


# ---------------------------------------------------------------- charts
def status_legend(ax, results, loc="lower left"):
    handles, labels = [], []
    for p, s, c in STATUS:
        n = sum(short(r["status"]) == s for r in results)
        handles.append(Patch(facecolor=c, edgecolor="none"))
        labels.append(f"{s} ({n})")
    ax.legend(handles, labels, title="MAE status", loc=loc, fontsize=8, title_fontsize=8,
              frameon=True, framealpha=0.95, edgecolor="#cccccc", labelcolor=INK)


LABEL_POS = {("N12", "N13"): 0.62, ("N4", "N12"): 0.4}
lat.LABEL_OFF["St. Louis"] = (-2.4, -0.5)


def draw_map(results, path):
    g = lat.build_graph()
    pos = nx.get_node_attributes(g, "pos")
    by = {tuple(r["name"].split("-")): r for r in results}
    fig, ax = plt.subplots(figsize=(13, 8))
    lat.setup_ax(ax)
    for (u, v), r in by.items():
        nx.draw_networkx_edges(g, pos, edgelist=[(u, v)], edge_color=color(r["status"]),
                               width=4.2, ax=ax)
    lat.draw_nodes(g, ax, pos)
    for (u, v), r in by.items():
        f = LABEL_POS.get((u, v), 0.5)
        (x0, y0), (x1, y1) = pos[u], pos[v]
        ax.text(x0 + f * (x1 - x0), y0 + f * (y1 - y0), f"{r['headroom']:+.1f}G" if abs(r["headroom"]) < 10 else f"{r['headroom']:+.0f}G",
                fontsize=7.5,
                color=INK, ha="center", va="center", zorder=6,
                fontweight="bold" if r["headroom"] <= 0 else "normal",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="#bbbbbb", lw=0.5))
    status_legend(ax, results)
    ax.set_title(f"20-Node 100G Backbone: MAE headroom per link (trigger {results[0]['trigger']:g}G = "
                 f"{TARGET_UTIL}% - {MAE_G:g}G MAE; Dec 2026 p95, simulated)", fontsize=12)
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_headroom(results, path):
    rs = sorted(results, key=lambda r: r["current"])
    fig, ax = plt.subplots(figsize=(10, 10))
    y = np.arange(len(rs))
    ax.barh(y, [r["current"] for r in rs], height=0.7, color=[color(r["status"]) for r in rs],
            edgecolor="white", linewidth=1)
    trig, tgt = rs[0]["trigger"], rs[0]["target"]
    ax.axvline(trig, color="#dc3c3d", ls="--", lw=1.5)
    ax.axvline(tgt, color=INK2, ls=":", lw=1.5)
    ax.text(trig - 0.8, len(rs) - 0.2, f"trigger {trig:g}G", ha="right", va="bottom", fontsize=8.5,
            color=INK)
    ax.text(tgt + 0.8, len(rs) - 0.2, f"target {tgt:g}G", ha="left", va="bottom", fontsize=8.5,
            color=INK)
    for i, r in enumerate(rs):
        inside = r["current"] > 40      # keep labels clear of the trigger/target lines
        ax.text(r["current"] - 0.8 if inside else r["current"] + 0.8, i,
                f"{r['current']:.1f}G  ({r['headroom']:+.1f}G)", va="center",
                ha="right" if inside else "left", fontsize=7.5,
                color="#ffffff" if inside else INK, fontweight="bold" if inside else "normal")
    ax.set_yticks(y, [f"{r['name']}  {r['metros']}" for r in rs], fontsize=8, color=INK)
    ax.set_xlim(0, 100)
    ax.set_ylim(-0.6, len(rs) + 0.4)
    ax.set_xlabel("Gbps (December 2026 p95, busier direction)", color=INK)
    ax.grid(axis="x", color=GRID)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(AXIS)
    ax.spines["bottom"].set_color(AXIS)
    status_legend(ax, results, loc="lower right")
    ax.set_title(f"Current load vs MAE trigger, every link (headroom in brackets)",
                 fontsize=12, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    rows, trend = read_load()
    write_links_csv(rows, os.path.join(HERE, "links.csv"))
    results = analyze(rows, trend)
    text = report(results)
    print(text)
    with open(os.path.join(HERE, "report.txt"), "w") as f:
        f.write(text + "\n")
    write_results_csv(results, os.path.join(HERE, "mae_results.csv"))
    draw_map(results, os.path.join(HERE, "mae_map.png"))
    draw_headroom(results, os.path.join(HERE, "mae_headroom.png"))
    gdir = os.path.join(HERE, "graphs")
    for r in results:
        if not r["status"].startswith("OK"):
            with contextlib.redirect_stdout(io.StringIO()):
                mae.graph(r, os.path.join(gdir, f"{r['name']}.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
