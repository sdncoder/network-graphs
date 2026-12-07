"""
mae_analysis.py - MAE-buffered link capacity analysis

  trigger  = capacity x target util - MAE
  headroom = trigger - current P95
  weeks to trigger = headroom / weekly growth
  order in = weeks to trigger - lead time

Run:
  python3 mae_analysis.py                          enter variables at prompts
  python3 mae_analysis.py link NAME CAP_G TARGET CURRENT MAE_G SLOPE_2WK_G [LEAD_WKS]
  python3 mae_analysis.py topology LINKS.csv       analyze every link in a topology
  python3 mae_analysis.py template TOPOLOGY.csv    make LINKS.csv to fill in

Utilization can be a percent (70) or a decimal (0.70).
Graphs need matplotlib; without it you still get the text analysis.
"""
import csv
import os
import sys
from datetime import date, timedelta

DEFAULT_TARGET = 0.70
DEFAULT_LEAD_WKS = 13
OUT_DIR = "mae-output"


def util(v):
    v = float(v)
    return v / 100 if v > 1 else v


def gbps(v):
    return float(str(v).upper().rstrip("G"))


# ---------------------------------------------------------------- analysis

def mae_analysis(name, circuit_g, target_util, current_util, mae_g, slope_2wk_g,
                 lead_time_wks=DEFAULT_LEAD_WKS):
    target_util, current_util = util(target_util), util(current_util)
    current = round(circuit_g * current_util, 3)
    target = round(circuit_g * target_util, 3)
    trigger = round(target - mae_g, 3)
    headroom = round(trigger - current, 3)
    slope_wk = slope_2wk_g / 2

    if headroom <= 0:
        wks = 0.0
    elif slope_wk <= 0:
        wks = float("inf")
    else:
        wks = round(headroom / slope_wk, 3)
    order_in = wks - lead_time_wks

    if headroom <= 0:
        status = "OVER TRIGGER - reroute now + expedite"
    elif order_in <= 0:
        status = "LATE - expedite order + TE stopgap"
    elif order_in <= 4:
        status = "ORDER NOW"
    else:
        status = "OK - monitor"

    return dict(name=name, circuit=circuit_g, target_util=target_util,
                current=current, target=target, trigger=trigger, mae=mae_g,
                headroom=headroom, slope_2wk=slope_2wk_g, lead=lead_time_wks,
                wks_to_trigger=wks, order_in=order_in,
                breakeven_2wk=max(headroom, 0) / lead_time_wks * 2, status=status)


# ---------------------------------------------------------------- text output

def ladder(r):
    """Headroom ladder: capacity, target, trigger, current."""
    w = max(len(f"{v:g}") for v in (r["circuit"], r["target"], r["trigger"], r["current"])) + 1

    def lvl(v):
        return f"{v:g}G".rjust(w + 1)

    pad = " " * (w + 1)
    lines = [f"{lvl(r['circuit'])}  ┤ circuit capacity"]
    if r["headroom"] > 0:
        lines += [
            f"{lvl(r['target'])}  ┤ {'target (' + format(r['target_util'], '.0%') + ')':<24}┐",
            f"{lvl(r['trigger'])}  ┤ {'trigger (target − MAE)':<24}┘ {r['mae']:g}G MAE buffer",
            f"{pad}  │ {'':<24}┐",
            f"{pad}  │ {'':<24}│ {r['headroom']:g}G headroom",
            f"{lvl(r['current'])}  ┤ {'current P95':<24}┘",
        ]
    else:
        levels = [(r["target"], f"target ({r['target_util']:.0%})"),
                  (r["trigger"], "trigger (target − MAE)"),
                  (r["current"], "current P95   <-- " + ("AT TRIGGER" if r["headroom"] == 0
                                   else f"{-r['headroom']:g}G OVER TRIGGER"))]
        for v, label in sorted(levels, key=lambda x: -x[0]):
            lines.append(f"{lvl(v)}  ┤ {label}")
    return "\n".join(lines)


def when(weeks):
    if weeks == float("inf"):
        return "never (no growth)"
    if weeks <= 0:
        return f"{-weeks:.0f} wks ago" if weeks < 0 else "now"
    return f"{weeks:.0f} wks ({(date.today() + timedelta(weeks=weeks)):%b %d, %Y})"


def report(r):
    print(f"\n=== {r['name']} ===")
    print(ladder(r))
    print(f"\nGrowth           : {r['slope_2wk']:g}G every 2 weeks")
    print(f"Trigger in       : {when(r['wks_to_trigger'])}")
    print(f"Order by         : {when(r['order_in'])}  ({r['lead']:g}-wk lead time)")
    if r["headroom"] > 0:
        print(f"Break-even growth: {r['breakeven_2wk']:.2f}G every 2 weeks")
    print(f"STATUS           : {r['status']}")


def summary(results):
    print(f"\n{'Link':<10} {'Cap':>5} {'Now':>6} {'Trig':>6} {'Room':>6} "
          f"{'Wks':>6} {'Order':>6}  Status")
    for r in sorted(results, key=lambda x: x["order_in"]):
        wks = "inf" if r["wks_to_trigger"] == float("inf") else f"{r['wks_to_trigger']:.0f}"
        order = "inf" if r["order_in"] == float("inf") else f"{r['order_in']:.0f}"
        print(f"{r['name']:<10} {r['circuit']:>4g}G {r['current']:>5.1f}G {r['trigger']:>5.1f}G "
              f"{r['headroom']:>5.1f}G {wks:>6} {order:>6}  {r['status']}")


# ---------------------------------------------------------------- graph

def graph(r, out):
    """Growth up to the order date, then through the lead time to the trigger."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(graph skipped: matplotlib not installed)")
        return

    slope = r["slope_2wk"] / 2
    if r["wks_to_trigger"] == float("inf"):
        print("(graph skipped: no growth, the link never reaches the trigger)")
        return
    trig = r["wks_to_trigger"]
    order = max(r["order_in"], 0)
    end = max(trig + 4, r["lead"] + 4)

    def load(w):
        return r["current"] + slope * w

    fig, ax = plt.subplots(figsize=(9, 5), dpi=120)
    if r["order_in"] > 0:
        ax.plot([0, order], [load(0), load(order)], color="#257de0", lw=2,
                label=f"Growth to order (wk 0–{order:.0f})")
        ax.annotate(f"Order wk {order:.0f}\n{load(order):.1f}G", (order, load(order)),
                    xytext=(-10, -48), textcoords="offset points", fontsize=9)
    ax.axvspan(order, order + r["lead"], color="#f47230", alpha=0.10)
    ax.plot([order, end], [load(order), load(end)], color="#f47230", lw=2, ls="--",
            label=f"Growth during lead time (wk {order:.0f}–{order + r['lead']:.0f})")
    lead_txt = f"{r['lead']:g}-wk lead time"
    if r["order_in"] <= 0:
        lead_txt += f"\n(order {-r['order_in']:.0f} wks late)"
    ax.text(order + r["lead"] / 2, 0.05, lead_txt, transform=ax.get_xaxis_transform(),
            ha="center", fontsize=9, color="#666666")
    ax.axhline(r["trigger"], color="#ec4647", ls="--", lw=1.5,
               label=f"Trigger {r['trigger']:g}G (target − MAE)")
    ax.axhline(r["target"], color="#888780", ls=":", lw=1.5,
               label=f"Target {r['target']:g}G")
    if r["headroom"] <= 0:
        ax.annotate("Over trigger now", (0, load(0)), xytext=(10, -18),
                    textcoords="offset points", fontsize=9, color="#ec4647")
    else:
        ax.axvline(trig, color="#888780", ls=":", lw=1)
        ax.plot([trig], [load(trig)], "o", color="#ec4647", ms=6, zorder=5)
        ax.annotate(f"Trigger wk {trig:.0f}", (trig, load(trig)),
                    xytext=(6, -16), textcoords="offset points", fontsize=9)
    ax.plot([0, order], [load(0), load(order)], "o", color="#257de0", ms=6, zorder=5)

    ax.set_xlim(0, end)
    ax.set_ylim(min(r["current"], r["trigger"]) - 5, max(r["target"], load(end)) + 2)
    ax.set_xlabel("Weeks from today")
    ax.set_ylabel("Gbps (P95)")
    ax.set_title(f"{r['name']}: growth to order and through lead time  "
                 f"[{r['status'].split(' - ')[0]}]",
                 fontsize=11)
    ax.grid(axis="y", color="#e7e7e7")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2, fontsize=8,
              frameon=False)
    fig.tight_layout()
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    fig.savefig(out)
    plt.close(fig)
    print(f"Graph            : {out}")


# ---------------------------------------------------------------- modes

def ask(prompt, default=None, cast=float):
    hint = f" [{default}]" if default is not None else ""
    while True:
        v = input(f"{prompt}{hint}: ").strip()
        if not v and default is not None:
            return cast(default)
        try:
            return cast(v)
        except ValueError:
            print("  enter a number")


def run_interactive():
    print("MAE link analysis - enter the link variables")
    name = input("Link name [link]: ").strip() or "link"
    r = mae_analysis(
        name=name,
        circuit_g=ask("Circuit size, G", 100),
        target_util=ask("Target utilization, %", 70),
        current_util=ask("Current P95 utilization, %"),
        mae_g=ask("Forecast MAE, G"),
        slope_2wk_g=ask("Growth every 2 weeks, G"),
        lead_time_wks=ask("Lead time, weeks", DEFAULT_LEAD_WKS),
    )
    report(r)
    graph(r, os.path.join(OUT_DIR, f"{name}.png"))


def run_link(a):
    lead = float(a[6]) if len(a) > 6 else DEFAULT_LEAD_WKS
    r = mae_analysis(a[0], *map(float, a[1:6]), lead_time_wks=lead)
    report(r)
    graph(r, os.path.join(OUT_DIR, f"{a[0]}.png"))


def run_topology(path, all_links=False):
    """LINKS.csv columns: a, z, bw, current_util, mae_g, slope_2wk_g
    optional: links (parallel count), target_util, lead_time_wks."""
    results = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if not row.get("current_util", "").strip():
                sys.exit(f"{path}: {row['a']}-{row['z']} has no current_util. "
                         f"Run: python3 mae_analysis.py template {path}")
            cap = gbps(row["bw"]) * int(row.get("links") or 1)
            results.append(mae_analysis(
                name=f"{row['a']}-{row['z']}",
                circuit_g=cap,
                target_util=row.get("target_util") or DEFAULT_TARGET,
                current_util=row["current_util"],
                mae_g=float(row["mae_g"]),
                slope_2wk_g=float(row["slope_2wk_g"]),
                lead_time_wks=float(row.get("lead_time_wks") or DEFAULT_LEAD_WKS),
            ))

    print(f"MAE analysis: {path}  ({len(results)} links)")
    summary(results)
    flagged = [r for r in results if all_links or not r["status"].startswith("OK")]
    for r in sorted(flagged, key=lambda x: x["order_in"]):
        report(r)
        graph(r, os.path.join(OUT_DIR, f"{r['name']}.png"))
    if not flagged:
        print("\nAll links OK. Add --all to print every link.")


def make_template(path):
    out = os.path.splitext(os.path.basename(path))[0] + "_links.csv"
    cols = ["a", "z", "links", "bw", "target_util", "current_util", "mae_g",
            "slope_2wk_g", "lead_time_wks"]
    with open(path, newline="") as f, open(out, "w", newline="") as g:
        w = csv.DictWriter(g, fieldnames=cols)
        w.writeheader()
        for row in csv.DictReader(f):
            w.writerow({"a": row["a"], "z": row["z"], "links": row.get("links") or 1,
                        "bw": row["bw"], "target_util": DEFAULT_TARGET,
                        "lead_time_wks": DEFAULT_LEAD_WKS})
    print(f"wrote {out}: fill in current_util, mae_g, slope_2wk_g for each link")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        run_interactive()
    elif args[0] == "link" and len(args) in (7, 8):
        run_link(args[1:])
    elif args[0] == "topology" and len(args) >= 2:
        run_topology(args[1], all_links="--all" in args)
    elif args[0] == "template" and len(args) == 2:
        make_template(args[1])
    else:
        print(__doc__)
