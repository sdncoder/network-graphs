"""
20-node backbone capacity analysis: 12-month link load from video and content
delivery traffic — NetworkX model.

Uses the topology of ../20node-4dc-model unchanged (20 US metros, 34 x 100G
links, DCs at N1 Seattle, N4 Chicago, N16 Albuquerque, N20 Miami) and the link
latency of ../20node-latency-analysis. Simulates one year of hourly traffic and
reports the load on every link, month by month.

REQUIREMENTS (from the request)
  V1. Video between data centers uses diverse-path traffic engineering.
  V2. Video is JPEG-XS over MPEG-TS.
  V3. Video load trends between 35% and 60% of the 100G links that carry it.
  C1. Content delivery is file based and intermittent.
  C2. Content delivery is 10% to 25% of the load on the 100G links.
  C3. Content delivery runs between data centers and POPs (peering hand-off).
  C4. Content delivery jobs run 2 to 11+ hours.
  T1. 12-month trend of the data, link load shown on the topology links.

ASSUMPTIONS (marked, not given in the request)
  Video
  VA1. Every video flow is sent hitlessly on two paths (SMPTE ST 2022-7):
       the full stream on path A and again on path B. A and B are node- and
       link-disjoint and do not pass through a third DC, so one failure never
       interrupts a channel and never moves video traffic.
  VA2. Channel mix: HD 1080p59.94 at 250 Mb/s and UHD 2160p59.94 at 1 Gb/s
       of JPEG-XS (about 10:1, visually lossless). On the wire add MPEG-TS
       (188-byte packets, PSI/PCR) and 7 TS packets per RTP/UDP/IPv4/Ethernet
       frame: x 1.092. So HD = 0.273 Gb/s and UHD = 1.092 Gb/s per channel.
       About 40% of each pair's video Gb/s is UHD.
  VA3. Video is mostly 24/7 channels; live events add 6-15% on top for a few
       evening hours (more on weekends). Channels are added month by month.
       Every DC pair sends the same channels in both directions.
  VA4. TE picks, per DC pair, one diverse A/B pair from all node- and link-
       disjoint pairs within 2.2x the fastest path and 40 ms RTT A/B skew,
       solved as one MILP: lowest total A + B latency such that every link
       that carries video carries between 1x and VIDEO_SPREAD x the load of
       the least-loaded one (so they can all sit in the 35-60% band), and
       every DC pair gets at least VIDEO_FLOOR of that load.
  Content
  CA1. POPs are the 16 transit nodes. A job moves files from a DC to a POP
       (DC -> POP direction). Large metros (tier 1) start 1.6x more jobs.
  CA2. A job pulls from the nearest DC half of the time, from one of the
       other three otherwise. Jobs never transit a third DC.
  CA3. Job length = 2 h + lognormal (median 3 h): median 5 h, about 7%
       run past 11 h, capped at 20 h. Rate = 1 to 3 Gb/s (paced transfer).
  CA4. Jobs start more often overnight (scheduled distribution) and the
       job count grows through the year.
  CA5. Content TE: at job start, of the 3 shortest paths, use the one that
       keeps the peak content load lowest (shortest wins within 3 points).
       If every path would push content above CONTENT_CAP (25%) or total
       load above TOTAL_CAP (90%) on a link, the job waits an hour and
       tries again (file jobs can wait).
  Measurement
  MA1. Links are full duplex. A link's load is its busier direction.
  MA2. Monthly figures per link: mean and 95th percentile (p95) of the
       hourly load. "Total" is the p95 of video + content per hour.
  MA3. The data is a seeded simulation (Jan-Dec 2026), not measurement.

Run:  python 20node-capacity-analysis/capacity_analysis.py
"""
import csv
import importlib.util
import itertools
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, BoundaryNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import networkx as nx
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

HERE = os.path.dirname(os.path.abspath(__file__))
_LAT = os.path.join(os.path.dirname(HERE), "20node-latency-analysis", "latency_analysis.py")
_spec = importlib.util.spec_from_file_location("latency_analysis", _LAT)
lat = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lat)
base = lat.base

DCS, SITES = base.DCS, base.SITES
POPS = [n for n in sorted(SITES, key=lambda n: int(n[1:])) if n not in DCS]
LINK_GBPS = 100
SEED = 7

# --- video (V*, VA*)
HD_GBPS, UHD_GBPS = 0.250 * 1.092, 1.000 * 1.092
UHD_SHARE = 0.40
VIDEO_BAND = (35.0, 60.0)          # % of 100G
VIDEO_SPREAD = 1.25                # max/min video load across video links (VA4)
VIDEO_FLOOR = 0.30                 # min DC-pair share of the least-loaded video link
VIDEO_JAN_MEAN = 37.5              # least-loaded video link, January mean %
VIDEO_DEC_P95 = 58.0               # most-loaded video link, December p95 %
MAX_SKEW_RTT_MS = 40
MAX_STRETCH = 2.2

# --- content (C*, CA*)
CONTENT_BAND = (10.0, 25.0)
CONTENT_CAP = 25.0
TOTAL_CAP = 90.0
TIER1 = {"Los Angeles", "San Francisco", "Dallas", "Atlanta", "Washington DC", "New York"}
JOB_GBPS = (1.0, 3.0)
CONTENT_GROWTH = 1.4               # December job rate vs January
CONTENT_JAN_TARGET = 11.0          # median link, January mean content %

YEAR = 2026
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
HOURS = np.arange(np.datetime64(f"{YEAR}-01-01T00"), np.datetime64(f"{YEAR+1}-01-01T00"),
                  np.timedelta64(1, "h"))
NH = len(HOURS)
MONTH_OF = (HOURS.astype("datetime64[M]").astype(int) % 12)
HOUR_OF_DAY = (HOURS.astype("datetime64[h]").astype(int) - 5) % 24      # US Eastern (no DST)
WEEKDAY = ((HOURS.astype("datetime64[D]").astype(int) + 3) % 7)          # 0 = Monday

VIDEO_C = "#257de0"     # categorical slot 1 (blue)
CONTENT_C = "#f47230"   # categorical slot 2 (orange)
BAND_C = "#e9e9e6"
INK, INK2 = "#191919", "#666666"
SEQ = ["#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96", "#0e3d7e"]   # blue 250..700


# ================================================================ topology
def build():
    g = lat.build_graph()
    links = sorted((tuple(sorted(e, key=lambda n: int(n[1:]))) for e in g.edges()),
                   key=lambda e: (int(e[0][1:]), int(e[1][1:])))
    return g, links


def directed_index(links):
    """(u, v) -> row in the hourly load arrays; each link has two directions."""
    idx = {}
    for i, (u, v) in enumerate(links):
        idx[(u, v)], idx[(v, u)] = 2 * i, 2 * i + 1
    return idx


def path_ms(g, p):
    return lat.path_ms(g, p)


# ================================================================ video TE (VA4)
def diverse_candidates(g, s, t):
    sub = g.subgraph([n for n in g if n in (s, t) or n not in DCS])
    paths = list(nx.all_simple_paths(sub, s, t, cutoff=9))
    fast = min(path_ms(g, p) for p in paths)
    paths = [p for p in paths if path_ms(g, p) <= MAX_STRETCH * fast]
    out = []
    for a, b in itertools.combinations(paths, 2):
        if set(a[1:-1]) & set(b[1:-1]):
            continue
        if {frozenset(e) for e in zip(a, a[1:])} & {frozenset(e) for e in zip(b, b[1:])}:
            continue
        a, b = sorted((a, b), key=lambda p: path_ms(g, p))
        if 2 * (path_ms(g, b) - path_ms(g, a)) <= MAX_SKEW_RTT_MS:
            out.append((a, b))
    return out


def video_te(g, links):
    """MILP: one diverse A/B pair per DC pair and a relative demand per pair,
    lowest total latency, every video link within [1, VIDEO_SPREAD]."""
    li = {frozenset(e): i for i, e in enumerate(links)}
    pairs = list(itertools.combinations(DCS, 2))
    cands = {p: diverse_candidates(g, *p) for p in pairs}
    X = [(pi, k) for pi, p in enumerate(pairs) for k in range(len(cands[p]))]
    nx_, ne, npr = len(X), len(links), len(pairs)
    M = np.zeros((ne, nx_))
    cost = np.zeros(nx_)
    for j, (pi, k) in enumerate(X):
        a, b = cands[pairs[pi]][k]
        cost[j] = path_ms(g, a) + path_ms(g, b)
        for p in (a, b):
            for e in zip(p, p[1:]):
                M[li[frozenset(e)], j] += 1
    big = 10.0
    # variables: x (flow on candidate), y (link carries video), z (candidate chosen)
    n = 2 * nx_ + ne
    eye_e, zero_ex = np.eye(ne), np.zeros((ne, nx_))
    D = np.zeros((npr, n))
    K = np.zeros((npr, n))
    for j, (pi, _) in enumerate(X):
        D[pi, j] = 1
        K[pi, nx_ + ne + j] = 1
    cons = [LinearConstraint(np.hstack([M, -eye_e, zero_ex]), 0, np.inf),
            LinearConstraint(np.hstack([M, -VIDEO_SPREAD * eye_e, zero_ex]), -np.inf, 0),
            LinearConstraint(D, VIDEO_FLOOR, np.inf),
            LinearConstraint(K, 1, 1),
            LinearConstraint(np.hstack([np.eye(nx_), np.zeros((nx_, ne)), -big * np.eye(nx_)]),
                             -np.inf, 0)]
    c = np.concatenate([cost, np.zeros(ne + nx_)])
    res = milp(c, constraints=cons,
               integrality=np.concatenate([np.zeros(nx_), np.ones(ne + nx_)]),
               bounds=Bounds(0, np.concatenate([np.full(nx_, np.inf), np.ones(ne + nx_)])))
    if res.x is None:
        raise SystemExit(f"video TE infeasible: {res.message}")
    x = res.x[:nx_]
    plan = {}
    for j, (pi, k) in enumerate(X):
        if x[j] > 1e-6:
            a, b = cands[pairs[pi]][k]
            plan[pairs[pi]] = dict(a=a, b=b, rel=float(x[j]),
                                   a_ms=path_ms(g, a), b_ms=path_ms(g, b),
                                   n_cands=len(cands[pairs[pi]]))
    return plan


def video_hourly(plan, links, idx, rng, adj=(1.0, 1.0)):
    """Hourly video Gb/s per directed link, and the channel plan per month."""
    rel_link = np.zeros(len(links))
    li = {frozenset(e): i for i, e in enumerate(links)}
    for v in plan.values():
        for p in (v["a"], v["b"]):
            for e in zip(p, p[1:]):
                rel_link[li[frozenset(e)]] += v["rel"]
    used = rel_link > 1e-9
    lo, hi = rel_link[used].min(), rel_link[used].max()

    # event layer (VA3): per pair, hourly fraction added on top of 24/7 channels
    days = NH // 24
    ev = {}
    for p in plan:
        e = np.zeros(NH)
        for d in range(days):
            wk = WEEKDAY[d * 24] >= 5
            if rng.random() < (0.8 if wk else 0.5):
                start = rng.integers(13 if wk else 18, 21)
                dur = rng.integers(3, 6)
                h0 = d * 24 + 5 + start          # Eastern -> UTC index
                e[h0:h0 + dur] += rng.uniform(0.06, 0.15)
        ev[p] = e[:NH]
    # month scale: least-loaded link Jan mean = VIDEO_JAN_MEAN,
    # most-loaded link Dec p95 = VIDEO_DEC_P95 (linear in between, small jitter)
    mean_f = 1 + np.mean([e.mean() for e in ev.values()])
    p95_f = 1 + np.mean([np.percentile(e, 95) for e in ev.values()])
    u_jan = VIDEO_JAN_MEAN / (lo * mean_f) * adj[0]
    u_dec = VIDEO_DEC_P95 / (hi * p95_f) * adj[1]
    jitter = np.concatenate([[0], rng.uniform(-0.01, 0.01, 10), [0]])
    unit = np.array([u_jan + (u_dec - u_jan) * m / 11 for m in range(12)]) * (1 + jitter)

    channels = {}
    load = np.zeros((2 * len(links), NH))
    for p, v in plan.items():
        base_gbps = np.zeros(12)
        ch = []
        for m in range(12):
            want = unit[m] * v["rel"] * LINK_GBPS / 100
            uhd = int(round(UHD_SHARE * want / UHD_GBPS))
            hd = int(round((want - uhd * UHD_GBPS) / HD_GBPS))
            ch.append((hd, uhd))
            base_gbps[m] = hd * HD_GBPS + uhd * UHD_GBPS
        channels[p] = ch
        hourly = base_gbps[MONTH_OF] * (1 + ev[p])
        for path in (v["a"], v["b"]):
            for x, y in zip(path, path[1:]):
                load[idx[(x, y)]] += hourly          # VA3: both directions
                load[idx[(y, x)]] += hourly
    return load, channels, used


# ================================================================ content (C*, CA*)
def content_paths(g):
    """3 shortest (km) simple paths DC -> POP that do not transit another DC."""
    out = {}
    for dc in DCS:
        sub = g.subgraph([n for n in g if n == dc or n not in DCS])
        for pop in POPS:
            gen = nx.shortest_simple_paths(sub, dc, pop, weight="route_km")
            out[(dc, pop)] = [p for _, p in zip(range(3), gen)]
    return out


def nearest_dc(g, pop):
    return min(DCS, key=lambda d: nx.shortest_path_length(
        g.subgraph([n for n in g if n == d or n not in DCS]), d, pop, weight="route_km"))


def simulate_content(g, links, idx, video, rate_scale, rng):
    paths = content_paths(g)
    near = {p: nearest_dc(g, p) for p in POPS}
    w = np.array([1.6 if SITES[p] in TIER1 else 1.0 for p in POPS])
    w /= w.sum()
    rows = {k: [[idx[(x, y)] for x, y in zip(p, p[1:])] for p in v] for k, v in paths.items()}
    kms = {k: [sum(g.edges[x, y]["route_km"] for x, y in zip(p, p[1:])) for p in v]
           for k, v in paths.items()}
    content = np.zeros_like(video)
    # CA4: hourly job starts; overnight (Eastern 22-06) 1.5x, daytime 0.8x; growth
    diurnal = np.where((HOUR_OF_DAY >= 22) | (HOUR_OF_DAY < 6), 1.5, 0.8)
    growth = 1 + (CONTENT_GROWTH - 1) * (np.arange(NH) / (NH - 1))
    lam = rate_scale * diurnal * growth
    stats = dict(jobs=0, waited=0, wait_h=0, dropped=0, hours=[], gbps=[])
    cap_c, cap_t = CONTENT_CAP * LINK_GBPS / 100, TOTAL_CAP * LINK_GBPS / 100
    for h in range(NH):
        for _ in range(rng.poisson(lam[h])):
            pop = POPS[rng.choice(len(POPS), p=w)]
            dc = near[pop] if rng.random() < 0.5 else rng.choice([d for d in DCS if d != near[pop]])
            dur = int(min(20, round(2 + rng.lognormal(math.log(3), 0.8))))
            gbps = rng.uniform(*JOB_GBPS)
            stats["jobs"] += 1
            stats["hours"].append(dur)
            stats["gbps"].append(gbps)
            placed = False
            for wait in range(25):
                t0 = h + wait
                t1 = min(NH, t0 + dur)
                if t0 >= NH:
                    break
                best = None
                for k, r in enumerate(rows[(dc, pop)]):
                    c_pk = content[r, t0:t1].max() + gbps
                    t_pk = (content[r, t0:t1] + video[r, t0:t1]).max() + gbps
                    if c_pk > cap_c or t_pk > cap_t:
                        continue
                    cand = (c_pk, kms[(dc, pop)][k], k)
                    if best is None or cand[0] < best[0] - 3:
                        best = cand
                if best is not None:
                    content[rows[(dc, pop)][best[2]], t0:t1] += gbps
                    if wait:
                        stats["waited"] += 1
                        stats["wait_h"] += wait
                    placed = True
                    break
            if not placed:
                stats["dropped"] += 1
    return content, stats


# ================================================================ monthly stats
def monthly(load_dir, links):
    """Per link and month: mean and p95 % of the busier direction (MA1, MA2)."""
    pct = load_dir / LINK_GBPS * 100
    ne = len(links)
    mean = np.zeros((ne, 12))
    p95 = np.zeros((ne, 12))
    for i in range(ne):
        for m in range(12):
            sel = MONTH_OF == m
            a, b = pct[2 * i, sel], pct[2 * i + 1, sel]
            mean[i, m] = max(a.mean(), b.mean())
            p95[i, m] = max(np.percentile(a, 95), np.percentile(b, 95))
    return mean, p95


def run(seed=SEED):
    g, links = build()
    idx = directed_index(links)
    rng = np.random.default_rng(seed)
    plan = video_te(g, links)
    state = rng.bit_generator.state
    video, channels, vused = video_hourly(plan, links, idx, rng)
    vm, vp = monthly(video, links)
    adj = (VIDEO_JAN_MEAN / vm[vused, 0].min(), VIDEO_DEC_P95 / vp[vused, 11].max())
    rng.bit_generator.state = state
    video, channels, vused = video_hourly(plan, links, idx, rng, adj)
    # calibrate the job rate so the median link's January content mean is the target
    scale = 1.0
    for _ in range(3):
        content, stats = simulate_content(g, links, idx, video, scale, np.random.default_rng(seed + 1))
        cm, _ = monthly(content, links)
        med = np.median(cm[:, 0])
        scale *= CONTENT_JAN_TARGET / med
    content, stats = simulate_content(g, links, idx, video, scale, np.random.default_rng(seed + 1))
    return dict(g=g, links=links, idx=idx, plan=plan, channels=channels, vused=vused,
                video=video, content=content, stats=stats, scale=scale)



# ================================================================ report
def fmt(p):
    return " - ".join(p)


def summarize(R):
    links = R["links"]
    vm, vp = monthly(R["video"], links)
    cm, cp = monthly(R["content"], links)
    tm, tp = monthly(R["video"] + R["content"], links)
    return dict(vm=vm, vp=vp, cm=cm, cp=cp, tm=tm, tp=tp)


def report(R, S):
    links, plan, g = R["links"], R["plan"], R["g"]
    vused = R["vused"]
    vm, vp, cm, cp, tm, tp = (S[k] for k in ("vm", "vp", "cm", "cp", "tm", "tp"))
    title = "20-Node Backbone Capacity Analysis: 12-Month Link Load (simulated Jan-Dec 2026)"
    out, ok = [title, "=" * len(title), ""], True

    def check(cond, msg):
        nonlocal ok
        ok &= bool(cond)
        out.append(f"  [{'PASS' if cond else 'FAIL'}] {msg}")

    out += ["Topology: ../20node-4dc-model (34 x 100G links). DCs N1 Seattle, N4 Chicago, "
            "N16 Albuquerque, N20 Miami. POPs = the 16 transit nodes.", ""]

    out.append("Video: JPEG-XS over MPEG-TS, hitless A/B (ST 2022-7) on diverse paths")
    out.append(f"  per channel on the wire: HD 1080p59.94 {HD_GBPS:.3f} Gb/s, UHD 2160p59.94 {UHD_GBPS:.3f} Gb/s "
               "(JPEG-XS 250 Mb/s / 1 Gb/s x 1.092 TS + RTP/UDP/IP/Ethernet)")
    out.append(f"  TE: {sum(v['n_cands'] for v in plan.values())} candidate diverse A/B pairs; "
               f"MILP keeps every video link within {VIDEO_SPREAD}x of the least loaded one")
    for (s, t), v in plan.items():
        hd0, uhd0 = R["channels"][(s, t)][0]
        hd1, uhd1 = R["channels"][(s, t)][11]
        g0 = hd0 * HD_GBPS + uhd0 * UHD_GBPS
        g1 = hd1 * HD_GBPS + uhd1 * UHD_GBPS
        out.append(f"  {s}-{t} {SITES[s]} - {SITES[t]}")
        out.append(f"     A {2*v['a_ms']:5.1f} ms RTT  {fmt(v['a'])}")
        out.append(f"     B {2*v['b_ms']:5.1f} ms RTT  {fmt(v['b'])}")
        out.append(f"     channels Jan {hd0} HD + {uhd0} UHD = {g0:.1f} Gb/s; Dec {hd1} HD + {uhd1} UHD = "
                   f"{g1:.1f} Gb/s (24/7, each direction, on A and on B)")
        a, b = v["a"], v["b"]
        check(not (set(a[1:-1]) & set(b[1:-1])) and
              not ({frozenset(e) for e in zip(a, a[1:])} & {frozenset(e) for e in zip(b, b[1:])}),
              "A and B share no link and no transit node")
        check(not (set(a + b) & (set(DCS) - {s, t})), "neither path transits another DC")
    out.append("")
    nv = int(vused.sum())
    out.append(f"Video load on the {nv} links that carry video (busier direction, % of 100G)")
    for m in range(12):
        out.append(f"  {MONTHS[m]}  mean {vm[vused, m].min():5.1f} - {vm[vused, m].max():5.1f}   "
                   f"p95 {vp[vused, m].min():5.1f} - {vp[vused, m].max():5.1f}")
    check(vm[vused].min() >= VIDEO_BAND[0] and vp[vused].max() <= VIDEO_BAND[1],
          f"V3 every video link, every month: mean >= {VIDEO_BAND[0]:.0f}% and p95 <= {VIDEO_BAND[1]:.0f}%")
    check(all(vm[vused, m + 1].mean() >= vm[vused, m].mean() - 0.5 for m in range(11)),
          "V3 video trends up month by month")
    out.append(f"  links with no video: {', '.join(f'{u}-{v}' for (u, v), x in zip(links, vused) if not x)}")
    out.append("")

    st = R["stats"]
    hrs = np.array(st["hours"])
    out.append("Content delivery: file jobs DC -> POP")
    out.append(f"  jobs in the year {st['jobs']:,}; job length median {np.median(hrs):.0f} h, "
               f"2-5 h {np.mean(hrs <= 5):.0%}, 6-11 h {np.mean((hrs > 5) & (hrs <= 11)):.0%}, "
               f"over 11 h {np.mean(hrs > 11):.0%}; rate {JOB_GBPS[0]:.0f}-{JOB_GBPS[1]:.0f} Gb/s")
    out.append(f"  jobs that waited for capacity {st['waited']:,} ({st['waited']/st['jobs']:.1%}), "
               f"average wait {st['wait_h']/max(1, st['waited']):.1f} h; jobs not placed within 24 h: {st['dropped']}")
    check(hrs.min() >= 2 and (hrs > 11).any(), "C4 jobs run 2 to 11+ hours")
    for m in range(12):
        out.append(f"  {MONTHS[m]}  mean {cm[:, m].min():5.1f} - {cm[:, m].max():5.1f} "
                   f"(median {np.median(cm[:, m]):4.1f})   p95 {cp[:, m].min():5.1f} - {cp[:, m].max():5.1f} "
                   f"(median {np.median(cp[:, m]):4.1f})")
    check(cp.max() <= CONTENT_BAND[1] + 1e-9, f"C2 content p95 never above {CONTENT_BAND[1]:.0f}% on any link")
    inband = (cp >= CONTENT_BAND[0]) & (cp <= CONTENT_BAND[1])
    out.append(f"  [INFO] C2 link-months with content p95 in {CONTENT_BAND[0]:.0f}-{CONTENT_BAND[1]:.0f}%: "
               f"{inband.sum()} of {inband.size} ({inband.mean():.0%})")
    low = [f"{u}-{v}" for (u, v), row in zip(links, cp) if (row < CONTENT_BAND[0]).any()]
    out.append(f"  [INFO] links below {CONTENT_BAND[0]:.0f}% content p95 in some month: {', '.join(low) or 'none'}")
    out.append("")

    out.append("Total load (video + content), p95 % per link")
    out.append(f"  {'link':<8}" + "".join(f"{m:>6}" for m in MONTHS) + "   video Dec  content Dec")
    order = np.argsort(-tp[:, 11])
    for i in order:
        u, v = links[i]
        out.append(f"  {u+'-'+v:<8}" + "".join(f"{x:6.1f}" for x in tp[i]) +
                   f"   {vp[i, 11]:8.1f}  {cp[i, 11]:10.1f}")
    check(tp.max() <= TOTAL_CAP, f"total p95 stays at or below {TOTAL_CAP:.0f}% on every link")
    i = order[0]
    out.append(f"  busiest link in December: {links[i][0]}-{links[i][1]} "
               f"{SITES[links[i][0]]} - {SITES[links[i][1]]} at {tp[i, 11]:.1f}% p95")
    out.append("")
    out.append("RESULT: " + ("all checks pass" if ok else "CHECK FAILED"))
    return out, ok


def write_csv(R, S):
    links = R["links"]
    with open(os.path.join(HERE, "link_load_monthly.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["link", "a_end", "b_end", "month", "video_mean_pct", "video_p95_pct",
                    "content_mean_pct", "content_p95_pct", "total_mean_pct", "total_p95_pct"])
        for i, (u, v) in enumerate(links):
            for m in range(12):
                w.writerow([f"{u}-{v}", SITES[u], SITES[v], f"{YEAR}-{m+1:02d}"] +
                           [f"{S[k][i, m]:.2f}" for k in ("vm", "vp", "cm", "cp", "tm", "tp")])
    # daily peak (busier direction), % of 100G
    days = HOURS.astype("datetime64[D]")
    ud = np.unique(days)
    pv = R["video"] / LINK_GBPS * 100
    pc = R["content"] / LINK_GBPS * 100
    with open(os.path.join(HERE, "link_load_daily.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "link", "video_peak_pct", "content_peak_pct", "total_peak_pct"])
        for d_i, d in enumerate(ud):
            sl = slice(d_i * 24, d_i * 24 + 24)
            for i, (u, v) in enumerate(links):
                r = (2 * i, 2 * i + 1)
                vv = max(pv[r[0], sl].max(), pv[r[1], sl].max())
                cc = max(pc[r[0], sl].max(), pc[r[1], sl].max())
                tt = max((pv[r[0], sl] + pc[r[0], sl]).max(), (pv[r[1], sl] + pc[r[1], sl]).max())
                w.writerow([str(d), f"{u}-{v}", f"{vv:.2f}", f"{cc:.2f}", f"{tt:.2f}"])


# ================================================================ drawing
LABEL_POS = {("N12", "N13"): 0.62, ("N4", "N12"): 0.4}   # keep link labels off metro names
lat.LABEL_OFF["St. Louis"] = (-2.4, -0.5)
BINS = [0, 20, 40, 60, 70, 80, 100]
CMAP = LinearSegmentedColormap.from_list("load", SEQ, N=len(SEQ))
NORM = BoundaryNorm(BINS, len(SEQ))


def load_color(x):
    return SEQ[min(len(SEQ) - 1, max(0, np.searchsorted(BINS, x, side="right") - 1))]


def bin_legend(ax, loc="lower left", fs=8):
    handles = [Patch(facecolor=c, edgecolor="none") for c in SEQ]
    labels = [f"{a}-{b}%" for a, b in zip(BINS, BINS[1:])]
    ax.legend(handles, labels, title="Link load (p95)", loc=loc, fontsize=fs, title_fontsize=fs,
              frameon=True, framealpha=0.95, edgecolor="#cccccc", labelcolor=INK)


def draw_load_map(R, S, m, path, title):
    g, links = R["g"], R["links"]
    pos = nx.get_node_attributes(g, "pos")
    fig, ax = plt.subplots(figsize=(13, 8))
    lat.setup_ax(ax)
    for i, (u, v) in enumerate(links):
        x = S["tp"][i, m]
        nx.draw_networkx_edges(g, pos, edgelist=[(u, v)], edge_color=load_color(x), width=4.2, ax=ax)
    lat.draw_nodes(g, ax, pos)
    for i, (u, v) in enumerate(links):
        f = LABEL_POS.get((u, v), 0.5)
        (x0, y0), (x1, y1) = pos[u], pos[v]
        ax.text(x0 + f * (x1 - x0), y0 + f * (y1 - y0), f"{S['tp'][i, m]:.0f}%", fontsize=7.5,
                color=INK, ha="center", va="center", zorder=6,
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="#bbbbbb", lw=0.5))
    bin_legend(ax)
    ax.set_title(title, fontsize=12)
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_monthly_maps(R, S, path):
    g, links = R["g"], R["links"]
    pos = nx.get_node_attributes(g, "pos")
    fig, axes = plt.subplots(4, 3, figsize=(16, 15))
    for m, ax in enumerate(axes.flat):
        lat.setup_ax(ax)
        for i, (u, v) in enumerate(links):
            nx.draw_networkx_edges(g, pos, edgelist=[(u, v)], edge_color=load_color(S["tp"][i, m]),
                                   width=2.8, ax=ax)
        lat.draw_nodes(g, ax, pos, scale=0.55, names=False)
        i = int(np.argmax(S["tp"][:, m]))
        ax.set_title(f"{MONTHS[m]} {YEAR}   busiest {links[i][0]}-{links[i][1]} {S['tp'][i, m]:.0f}%",
                     fontsize=10, fontweight="bold")
    bin_legend(axes.flat[-1], fs=7)
    fig.suptitle("Monthly link load, video + content, p95 of the busier direction "
                 "(simulated Jan-Dec 2026)", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=90, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _panel(ax, x, mean_lo, mean_hi, med, color, band, title, ylab=True):
    ax.axhspan(*band, color=BAND_C, zorder=0)
    ax.text(0.1, band[1] - 0.8, f"target {band[0]:.0f}-{band[1]:.0f}%", fontsize=8, color=INK2,
            va="top")
    ax.fill_between(x, mean_lo, mean_hi, color=color, alpha=0.22, lw=0, zorder=1)
    ax.plot(x, med, color=color, lw=2, marker="o", ms=4, zorder=2)
    ax.set_xticks(x, MONTHS, fontsize=8, color=INK2)
    ax.set_ylim(0, 100)
    ax.set_title(title, fontsize=11, color=INK, loc="left")
    ax.grid(axis="y", color="#e6e6e6", lw=0.8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#bbbbbb")
    ax.tick_params(colors=INK2, labelsize=8)
    if ylab:
        ax.set_ylabel("% of 100G (busier direction)", fontsize=9, color=INK2)


def draw_trend(R, S, path):
    x = np.arange(12)
    vu = R["vused"]
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2), sharey=True)
    vp, cp, tp = S["vp"][vu], S["cp"], S["tp"]
    _panel(axes[0], x, vp.min(0), vp.max(0), np.median(vp, 0), VIDEO_C, VIDEO_BAND,
           f"Video, {int(vu.sum())} links that carry video")
    _panel(axes[1], x, cp.min(0), cp.max(0), np.median(cp, 0), CONTENT_C, CONTENT_BAND,
           "Content delivery, all 34 links", ylab=False)
    ax = axes[2]
    _panel(ax, x, tp.min(0), tp.min(0), np.median(tp, 0), SEQ[-1], (0, 0),
           "Total (video + content), all 34 links", ylab=False)
    ax.lines[0].remove()
    ax.texts[0].remove()
    ax.axhline(TOTAL_CAP, color=INK2, lw=1)
    ax.text(0.1, TOTAL_CAP + 1.2, f"planning ceiling {TOTAL_CAP:.0f}%", fontsize=8, color=INK2)
    groups = ((tp[vu], VIDEO_C, "links with video"), (tp[~vu], "#00b894", "links without video"))
    for d, col, name in groups:
        ax.fill_between(x, d.min(0), d.max(0), color=col, alpha=0.22, lw=0)
        ax.plot(x, np.median(d, 0), color=col, lw=2, marker="o", ms=4)
        ax.text(11.2, np.median(d, 0)[-1], name, fontsize=8, color=INK, va="center")
    ax.set_xlim(-0.5, 14.5)
    fig.suptitle("12-month link load trend, p95 of hourly load (simulated Jan-Dec 2026)",
                 fontsize=13, color=INK)
    fig.tight_layout(rect=(0, 0.06, 1, 0.95))
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_heatmap(R, S, path):
    links = R["links"]
    order = np.argsort(-S["tp"][:, 11])
    data = S["tp"][order]
    fig, ax = plt.subplots(figsize=(11, 13))
    ax.imshow(data, cmap=CMAP, norm=NORM, aspect="auto")
    for r in range(data.shape[0]):
        for c in range(12):
            v = data[r, c]
            ax.text(c, r, f"{v:.0f}", ha="center", va="center", fontsize=7.5,
                    color="white" if v >= 40 else INK)
    ax.set_xticks(range(12), MONTHS, fontsize=9)
    ylabels = [f"{links[i][0]}-{links[i][1]}  {SITES[links[i][0]]} - {SITES[links[i][1]]}"
               + ("  (video)" if R["vused"][i] else "") for i in order]
    ax.set_yticks(range(len(order)), ylabels, fontsize=8)
    ax.tick_params(length=0, colors=INK)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xticks(np.arange(-.5, 12, 1), minor=True)
    ax.set_yticks(np.arange(-.5, len(order), 1), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="minor", length=0)
    bin_legend(ax, loc="upper left", fs=7)
    ax.legend_.set_bbox_to_anchor((1.01, 1.0))
    ax.set_title("Total link load by month, p95 % of 100G (video + content), busiest in December first\n"
                 "simulated Jan-Dec 2026", fontsize=11, color=INK)
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_dec_bars(R, S, path):
    links = R["links"]
    order = np.argsort(S["tm"][:, 11])
    fig, ax = plt.subplots(figsize=(11, 11))
    y = np.arange(len(order))
    v = S["vm"][order, 11]
    c = S["cm"][order, 11]
    ax.barh(y, v, color=VIDEO_C, height=0.7, edgecolor="white", lw=1, label="video, mean")
    ax.barh(y, c, left=v, color=CONTENT_C, height=0.7, edgecolor="white", lw=1,
            label="content delivery, mean")
    ax.scatter(S["tp"][order, 11], y, marker="|", s=160, color=INK, lw=2, zorder=3,
               label="total p95 (busy hours)")
    for yy, tv in zip(y, S["tp"][order, 11]):
        ax.text(tv + 1, yy, f"{tv:.0f}%", va="center", fontsize=7.5, color=INK)
    ax.set_yticks(y, [f"{links[i][0]}-{links[i][1]}  {SITES[links[i][0]]} - {SITES[links[i][1]]}"
                      for i in order], fontsize=8, color=INK)
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of 100G, busier direction", fontsize=9, color=INK2)
    ax.axvline(TOTAL_CAP, color=INK2, lw=1, ls="-", alpha=0.5)
    ax.grid(axis="x", color="#e6e6e6", lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(loc="lower right", fontsize=9, frameon=False, labelcolor=INK)
    ax.set_title("December link load by traffic type (simulated)", fontsize=12, color=INK, loc="left")
    fig.savefig(path, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    R = run()
    S = summarize(R)
    lines, ok = report(R, S)
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(HERE, "report.txt"), "w") as f:
        f.write(text + "\n")
    write_csv(R, S)
    draw_load_map(R, S, 11, os.path.join(HERE, "link_load_map.png"),
                  "20-Node 100G Backbone: December Link Load, video + content "
                  "(p95 of busier direction, simulated)")
    draw_load_map(R, S, 0, os.path.join(HERE, "link_load_map_jan.png"),
                  "20-Node 100G Backbone: January Link Load, video + content "
                  "(p95 of busier direction, simulated)")
    draw_monthly_maps(R, S, os.path.join(HERE, "link_load_monthly_maps.png"))
    draw_trend(R, S, os.path.join(HERE, "link_load_trend.png"))
    draw_heatmap(R, S, os.path.join(HERE, "link_load_heatmap.png"))
    draw_dec_bars(R, S, os.path.join(HERE, "link_load_december.png"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
