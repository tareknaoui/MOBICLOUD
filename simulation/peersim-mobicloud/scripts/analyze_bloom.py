#!/usr/bin/env python3
"""Step 2 analysis: Bloom-filter gossip, 30 seeds per config (results/bloom)."""
import glob
import json
import math
import statistics as st
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results" / "bloom"
FIG = ROOT / "results" / "figures" / "etape2"
FIG.mkdir(parents=True, exist_ok=True)

MODES = ["full", "bloom-fixed", "bloom-nosalt", "bloom-salt", "bloom-salt-ae"]
LABEL = {"full": "Échange complet", "bloom-fixed": "Bloom fixe 1024 bits, sans sel",
         "bloom-nosalt": "Bloom 1 %, sans sel", "bloom-salt": "Bloom 1 %, salé",
         "bloom-salt-ae": "Bloom 1 %, salé + anti-entropie"}
COLOR = {"full": "#555555", "bloom-fixed": "#c0392b", "bloom-nosalt": "#e07b1a",
         "bloom-salt": "#2a6fdb", "bloom-salt-ae": "#2a9d6f"}
# columns: cycle avg converged alive missing bytes_cycle entries_cycle rounds_cycle bytes_total


def runs(cfg):
    out = []
    for p in sorted(glob.glob(str(RES / cfg / "seed-*.csv"))):
        out.append([[float(x) for x in l.split(";")] for l in open(p, encoding="utf-8") if l.strip()])
    return out


T = {1: 12.706, 9: 2.262, 19: 2.093, 29: 2.045}


def ci(v):
    v = [x for x in v if x == x]
    if not v:
        return dict(n=0, mean=float("nan"), lo=float("nan"), hi=float("nan"), med=float("nan"), q1=float("nan"), q3=float("nan"))
    n = len(v); m = st.fmean(v); sd = st.stdev(v) if n > 1 else 0
    t = T[max(k for k in T if k <= max(1, n - 1))]
    q = st.quantiles(v, n=4, method="inclusive") if n > 1 else [v[0]] * 3
    return dict(n=n, mean=m, lo=m - t * sd / math.sqrt(n), hi=m + t * sd / math.sqrt(n), med=q[1], q1=q[0], q3=q[2],
                min=min(v), max=max(v))


def metrics(cfg):
    R = runs(cfg)
    conv, endpct, endmiss, bytes_conv, steady, steady_round, never = [], [], [], [], [], [], 0
    frac_ok, miss_after = [], []
    for rows in R:
        hit = next((r for r in rows if r[3] > 0 and r[2] >= r[3]), None)
        if hit is None:
            never += 1
            conv.append(float("nan")); bytes_conv.append(float("nan"))
        else:
            conv.append(hit[0]); bytes_conv.append(hit[8])
        last = rows[-1]
        endpct.append(100 * last[2] / last[3]); endmiss.append(last[4])
        tail = rows[-10:]
        steady.append(st.fmean(r[5] for r in tail))
        steady_round.append(st.fmean(r[5] / r[7] for r in tail if r[7]))
        after = rows[10:]
        frac_ok.append(100 * sum(1 for r in after if r[2] >= r[3]) / len(after))
        miss_after.append(st.fmean(r[4] for r in after))
    return dict(cfg=cfg, seeds=len(R), never=never, conv=ci(conv), endpct=ci(endpct), endmiss=ci(endmiss),
                bytes_conv=ci(bytes_conv), steady=ci(steady), steady_round=ci(steady_round),
                frac_ok=ci(frac_ok), miss_after=ci(miss_after))


def mean_curve(cfg, col):
    R = runs(cfg)
    n = min(len(r) for r in R)
    return [i for i in range(n)], [st.fmean(r[i][col] for r in R) for i in range(n)], \
           [st.quantiles([r[i][col] for r in R], n=4, method="inclusive") for i in range(n)]


def plot_modes(suffix, col, ylabel, title, fname, log=True, xmax=30, ymin=None):
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for m in MODES:
        x, y, q = mean_curve(f"{m}-1000{suffix}", col)
        x, y, q = x[:xmax + 1], y[:xmax + 1], q[:xmax + 1]
        yy = [max(v, 0.5) for v in y] if log else y
        ax.plot(x, yy, label=LABEL[m], color=COLOR[m], linewidth=1.8)
        ax.fill_between(x, [max(a[0], 0.5) if log else a[0] for a in q], [max(a[2], 0.5) if log else a[2] for a in q],
                        color=COLOR[m], alpha=0.15, linewidth=0)
    if log:
        ax.set_yscale("log")
    if ymin is not None:
        ax.set_ylim(bottom=ymin)
    ax.set_xlabel("Cycle de gossip"); ax.set_ylabel(ylabel); ax.set_title(title, fontsize=11)
    ax.grid(alpha=0.3, which="both"); ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="center right")
    fig.tight_layout(); p = FIG / fname; fig.savefig(p, dpi=200); plt.close(fig)
    return p


def main():
    cfgs = sorted(p.name for p in RES.iterdir() if p.is_dir())
    M = {c: metrics(c) for c in cfgs}
    (RES / "metrics.json").write_text(json.dumps(M, indent=1), encoding="utf-8")
    figs = {
        "missing": plot_modes("", 4, "Entrées manquantes (somme, log)",
                              "Entrées manquantes, N = 1 000, 500 blocs, 30 graines", "missing.png", ymin=0.5),
        "bytes": plot_modes("", 5, "Octets par cycle (log)",
                            "Trafic gossip par cycle, N = 1 000, 30 graines", "bytes.png", xmax=59, ymin=1e5),
        "churn": plot_modes("-churn20", 4, "Entrées manquantes (somme, log)",
                            "Entrées manquantes sous churn 20 %, N = 1 000, 30 graines", "churn.png", xmax=59, ymin=0.5),
    }
    for c in cfgs:
        m = M[c]
        print(f"{c:28s} conv={m['conv']['mean']:.2f}[{m['conv']['lo']:.2f},{m['conv']['hi']:.2f}] "
              f"never={m['never']}/{m['seeds']} end%={m['endpct']['mean']:.2f} endmiss={m['endmiss']['mean']:.1f} "
              f"MBconv={m['bytes_conv']['mean']/1e6:.1f} steadyMB/cyc={m['steady']['mean']/1e6:.2f} "
              f"B/round={m['steady_round']['mean']:.0f} ok%>10={m['frac_ok']['mean']:.1f} "
              f"miss>10={m['miss_after']['mean']:.2f}")
    print(figs)


if __name__ == "__main__":
    main()
