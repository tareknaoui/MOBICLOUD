#!/usr/bin/env python3
"""Step 3 analysis: event-driven validation (results/ed) vs cycle-driven references (results/bloom)."""
import glob
import json
import statistics as st
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze_bloom import ci, metrics as gossip_metrics_bloom  # noqa: F401  (ci reused)
import analyze_bloom

ROOT = Path(__file__).resolve().parent.parent
ED = ROOT / "results" / "ed"
CD = ROOT / "results" / "bloom"
FIG = ROOT / "results" / "figures" / "etape3"
FIG.mkdir(parents=True, exist_ok=True)


def runs(base, cfg):
    out = []
    for p in sorted(glob.glob(str(base / cfg / "seed-*.csv"))):
        out.append([[float(x) for x in l.split(";")] for l in open(p, encoding="utf-8") if l.strip()])
    return out


def gossip(base, cfg):
    analyze_bloom.RES = base
    m = analyze_bloom.metrics(cfg)
    # per-seed convergence cycles, for the comparison table
    return m


def bully(cfg, kill=20):
    """columns: cycle superpeers covered alive orphans"""
    R = runs(ED, cfg)
    pre_sp, pre_cov, post_cov, delay, split, gaps, one = [], [], [], [], [], [], []
    for rows in R:
        pre = rows[kill - 1]
        pre_sp.append(pre[1]); pre_cov.append(100 * pre[2] / pre[3])
        last = rows[-1]; post_cov.append(100 * last[2] / last[3])
        target = 0.95 * last[2]
        d = next((r[0] - kill for r in rows[kill:] if r[2] >= target and r[1] >= 1), float("nan"))
        delay.append(d)
        stable = [r for r in rows[3:] if not (kill <= r[0] < kill + (d if d == d else 0) + 1)]
        split.append(100 * sum(1 for r in stable if r[1] >= 2) / len(stable))
        gaps.append(100 * sum(1 for r in stable if r[1] == 0) / len(stable))
        one.append(100 * sum(1 for r in stable if r[1] == 1) / len(stable))
    return dict(cfg=cfg, seeds=len(R), pre_sp=ci(pre_sp), pre_cov=ci(pre_cov), post_cov=ci(post_cov),
                delay=ci(delay), split=ci(split), gaps=ci(gaps), one=ci(one),
                split_seeds=sum(1 for s in split if s > 0))


def curve(base, cfg, col, frac=None):
    R = runs(base, cfg)
    n = min(len(r) for r in R)
    if frac:
        return list(range(n)), [st.fmean(100 * r[i][col] / r[i][frac] for r in R) for i in range(n)]
    return list(range(n)), [st.fmean(r[i][col] for r in R) for i in range(n)]


def style(ax, xl, yl, title, log=False):
    if log:
        ax.set_yscale("log")
    ax.set_xlabel(xl); ax.set_ylabel(yl); ax.set_title(title, fontsize=11)
    ax.grid(alpha=0.3, which="both"); ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8)


def fig_gossip():
    fig, ax = plt.subplots(figsize=(7, 3.8))
    series = [(CD, "bloom-salt-ae-1000", "Cycles (étape 2)", "#2a9d6f", "-"),
              (ED, "ed-bloom-salt-ae-1000-loss0", "Événementiel, 0 % pertes", "#2a6fdb", "--"),
              (ED, "ed-bloom-salt-ae-1000-loss10", "Événementiel, 10 % pertes", "#e07b1a", "--"),
              (ED, "ed-bloom-salt-ae-1000-loss5-lathigh", "Événementiel, 5 % pertes, latence 0,5–1,5 s", "#c0392b", ":"),
              (CD, "bloom-nosalt-1000", "Sans sel, cycles", "#999999", "-"),
              (ED, "ed-bloom-nosalt-1000-loss0", "Sans sel, événementiel 0 %", "#555555", "--")]
    for base, cfg, lab, col, ls in series:
        x, y = curve(base, cfg, 4)
        ax.plot(x[:31], [max(v, 0.5) for v in y[:31]], ls, color=col, label=lab, linewidth=1.8)
    style(ax, "Cycle (= période de gossip de 2 s)", "Entrées manquantes (somme, log)",
          "Gossip Bloom salé + AE : cycles contre événementiel, N = 1 000", log=True)
    fig.tight_layout(); fig.savefig(FIG / "gossip.png", dpi=200); plt.close(fig)


def fig_churn():
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for base, cfg, lab, col, ls in [(CD, "bloom-salt-ae-1000-churn20", "Cycles (étape 2)", "#2a9d6f", "-"),
                                    (ED, "ed-bloom-salt-ae-1000-loss0-churn20", "Événementiel, 0 % pertes", "#2a6fdb", "--"),
                                    (ED, "ed-bloom-salt-ae-1000-loss5-churn20", "Événementiel, 5 % pertes", "#e07b1a", "--")]:
        x, y = curve(base, cfg, 4)
        ax.plot(x, [max(v, 0.5) for v in y], ls, color=col, label=lab, linewidth=1.6)
    style(ax, "Cycle (2 s)", "Entrées manquantes (somme, log)",
          "Bloom salé + AE sous churn stationnaire 20 %, N = 1 000", log=True)
    fig.tight_layout(); fig.savefig(FIG / "churn.png", dpi=200); plt.close(fig)


def fig_cluster():
    fig, ax = plt.subplots(figsize=(7, 3.4))
    for cfg, lab, col, ls in [("cd-bully-cluster50-killall", "Cycles", "#555555", "-"),
                              ("ed-bully-cluster50-loss0", "Événementiel, 0 %", "#2a9d6f", "--"),
                              ("ed-bully-cluster50-loss10", "Événementiel, 10 %", "#e07b1a", "--"),
                              ("ed-bully-cluster50-loss20", "Événementiel, 20 %", "#c0392b", "--")]:
        x, y = curve(ED, cfg, 1)
        ax.plot(x[:41], y[:41], ls, color=col, label=lab, linewidth=1.6, drawstyle="steps-post")
    ax.axvline(20, color="#999", lw=0.8); ax.text(20.3, 1.6, "panne du super-pair", fontsize=8, color="#666")
    style(ax, "Cycle (2 s)", "Super-pairs (moyenne sur 30 graines)",
          "Cluster complet de 50 nœuds : nombre de super-pairs")
    ax.set_ylim(0, 2)
    fig.tight_layout(); fig.savefig(FIG / "cluster.png", dpi=200); plt.close(fig)


def fig_bully1000():
    fig, ax = plt.subplots(figsize=(7, 3.4))
    for cfg, lab, col, ls in [("cd-bully-1000-killall", "Cycles", "#555555", "-"),
                              ("ed-bully-1000-loss0", "Événementiel, 0 %", "#2a9d6f", "--"),
                              ("ed-bully-1000-loss10", "Événementiel, 10 %", "#e07b1a", "--"),
                              ("ed-bully-1000-loss5-lathigh", "Événementiel, 5 %, latence 0,5–1,5 s", "#c0392b", ":")]:
        x, y = curve(ED, cfg, 2, frac=3)
        ax.plot(x, y, ls, color=col, label=lab, linewidth=1.6, drawstyle="steps-post")
    ax.axvline(20, color="#999", lw=0.8)
    style(ax, "Cycle (2 s)", "Nœuds couverts (%)",
          "N = 1 000, k = 10 : nœuds ayant un super-pair voisin ; tous tués au cycle 20")
    fig.tight_layout(); fig.savefig(FIG / "bully1000.png", dpi=200); plt.close(fig)


def main():
    G = {}
    for c in sorted(p.name for p in ED.iterdir() if p.is_dir() and "bully" not in p.name):
        G[c] = gossip(ED, c)
    for c in ["full-1000", "bloom-nosalt-1000", "bloom-salt-ae-1000", "full-1000-churn20", "bloom-salt-ae-1000-churn20"]:
        G["cd-" + c] = gossip(CD, c)
    Bm = {c: bully(c) for c in sorted(p.name for p in ED.iterdir() if p.is_dir() and "bully" in p.name)}
    (ED / "metrics.json").write_text(json.dumps(dict(gossip=G, bully=Bm), indent=1), encoding="utf-8")
    fig_gossip(); fig_churn(); fig_cluster(); fig_bully1000()
    for c, m in G.items():
        print(f"{c:42s} ok={m['seeds']-m['never']}/{m['seeds']} conv={m['conv']['mean']:.2f}[{m['conv']['lo']:.2f},{m['conv']['hi']:.2f}] "
              f"med={m['conv']['med']} MBconv={m['bytes_conv']['mean']/1e6:.1f} steady={m['steady']['mean']/1e6:.2f} "
              f"ok%>10={m['frac_ok']['mean']:.1f} endmiss={m['endmiss']['mean']:.1f}")
    for c, m in Bm.items():
        print(f"{c:42s} preSP={m['pre_sp']['mean']:.1f} preCov={m['pre_cov']['mean']:.1f} delay={m['delay']['mean']:.2f}"
              f"[{m['delay']['lo']:.2f},{m['delay']['hi']:.2f}] max={m['delay'].get('max')} postCov={m['post_cov']['mean']:.1f} "
              f"one={m['one']['mean']:.2f} split={m['split']['mean']:.2f}% ({m['split_seeds']} seeds) gaps={m['gaps']['mean']:.2f}%")


if __name__ == "__main__":
    main()
