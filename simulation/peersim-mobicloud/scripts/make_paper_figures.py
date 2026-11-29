#!/usr/bin/env python3
"""Paper figures (revision): six vector PDFs, 8 in wide, no in-plot title.

Fonts: tick labels 11 pt, axis labels 12 pt, legend 10 pt.
Sources: results/multiseed (step 1, 30 seeds) and results/bloom (step 2, 30 seeds).
Output: paper_figures/*.pdf

  fig_convergence.pdf   step 1  replaces Figs/Simulation/convergence.png
  fig_battery.pdf       step 1  replaces the battery-survival figure
  fig_superpeers.pdf    step 1  replaces the super-peer / Bully figure
  fig_churn.pdf         step 2  replaces Figs/Simulation/convergence-churn.png (stationary churn)
  fig_missing.pdf       step 2  new: missing entries per gossip mode
  fig_traffic.pdf       step 2  new: traffic per cycle per gossip mode
"""
import csv
import glob
import statistics as st
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
MS = ROOT / "results" / "multiseed"
BL = ROOT / "results" / "bloom"
OUT = ROOT / "paper_figures"
OUT.mkdir(exist_ok=True)

W, H = 8.0, 4.2
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "xtick.labelsize": 11, "ytick.labelsize": 11,
    "axes.labelsize": 12,
    "legend.fontsize": 10,
    "pdf.fonttype": 42,          # embed TrueType fonts (editable, accepted by publishers)
    "axes.spines.top": False, "axes.spines.right": False,
})

PAL = ["#2a6fdb", "#e07b1a", "#2a9d6f", "#c0392b", "#7b4fc9"]
MODES = ["full", "bloom-fixed", "bloom-nosalt", "bloom-salt", "bloom-salt-ae"]
MLAB = {"full": "Full exchange", "bloom-fixed": "Bloom, fixed 1024 bits, unsalted",
        "bloom-nosalt": "Bloom 1%, unsalted", "bloom-salt": "Bloom 1%, salted",
        "bloom-salt-ae": "Bloom 1%, salted + anti-entropy"}
MCOL = {"full": "#555555", "bloom-fixed": "#c0392b", "bloom-nosalt": "#e07b1a",
        "bloom-salt": "#2a6fdb", "bloom-salt-ae": "#2a9d6f"}


def per_cycle(name):
    with open(MS / name / "per-cycle.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def band(ax, rows, col, label, color, scale=1.0, xmax=None):
    if xmax is not None:
        rows = [r for r in rows if int(r["cycle"]) <= xmax]
    x = [int(r["cycle"]) for r in rows]
    g = lambda k: [float(r[f"{col}_{k}"]) * scale for r in rows]
    ax.fill_between(x, g("q1"), g("q3"), color=color, alpha=0.12, linewidth=0)
    ax.fill_between(x, g("ci_low"), g("ci_high"), color=color, alpha=0.30, linewidth=0)
    ax.plot(x, g("mean"), color=color, label=label, linewidth=1.8)


def seeds(cfg):
    return [[[float(v) for v in l.split(";")] for l in open(p, encoding="utf-8") if l.strip()]
            for p in sorted(glob.glob(str(BL / cfg / "seed-*.csv")))]


def mode_curves(ax, suffix, col, xmax, floor):
    for m in MODES:
        R = seeds(f"{m}-1000{suffix}")
        n = min(min(len(r) for r in R), xmax + 1)
        x = list(range(n))
        mean = [max(st.fmean(r[i][col] for r in R), floor) for i in range(n)]
        q = [st.quantiles([r[i][col] for r in R], n=4, method="inclusive") for i in range(n)]
        ax.fill_between(x, [max(a[0], floor) for a in q], [max(a[2], floor) for a in q],
                        color=MCOL[m], alpha=0.15, linewidth=0)
        ax.plot(x, mean, color=MCOL[m], label=MLAB[m], linewidth=1.8)
    ax.set_yscale("log")


def finish(fig, ax, name, legend_loc="best"):
    ax.grid(alpha=0.3, which="major")
    if legend_loc == "above":
        ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.02, 1, 0.2), mode="expand", ncol=2)
    else:
        ax.legend(frameon=False, loc=legend_loc)
    fig.tight_layout()
    fig.savefig(OUT / name, format="pdf")
    plt.close(fig)
    print(OUT / name)


# 1. Convergence vs N (step 1)
fig, ax = plt.subplots(figsize=(W, H))
for c, n in zip(PAL, [100, 500, 1000, 5000, 10000]):
    band(ax, per_cycle(f"mobicloud-{n}"), "converged", f"N = {n:,}", c, scale=100.0 / n, xmax=10)
ax.set_xlabel("Gossip cycle")
ax.set_ylabel("Converged nodes (%)")
ax.set_ylim(0, 102)
finish(fig, ax, "fig_convergence.pdf", "lower right")

# 2. Battery survival (step 1)
fig, ax = plt.subplots(figsize=(W, H))
for c, f in zip(PAL, [2, 3, 5]):
    band(ax, per_cycle(f"mobicloud-battery-fanout{f}-1000"), "alive", f"Fan-out {f}", c, scale=0.1)
ax.axvline(40, color="grey", linestyle="--", linewidth=1)
ax.set_xlabel("Cycle")
ax.set_ylabel("Nodes alive (%)")
ax.set_ylim(0, 102)
finish(fig, ax, "fig_battery.pdf", "lower left")

# 3. Super-peers after failure of the best super-peer at cycle 20 (step 1)
fig, ax = plt.subplots(figsize=(W, H))
band(ax, per_cycle("bully-churn-1000"), "superpeers", "Active super-peers", PAL[0])
ax.axvline(20, color=PAL[3], linestyle="--", linewidth=1, label="Failure of the best super-peer")
ax.set_ylim(bottom=0)
ax.set_xlabel("Cycle")
ax.set_ylabel("Super-peers")
finish(fig, ax, "fig_superpeers.pdf", "lower right")

# 4. Churn: missing entries under 20 % stationary churn (step 2)
fig, ax = plt.subplots(figsize=(W, H))
mode_curves(ax, "-churn20", 4, 59, 0.5)
ax.set_ylim(bottom=0.5)
ax.set_xlabel("Gossip cycle")
ax.set_ylabel("Missing entries (sum over nodes)")
finish(fig, ax, "fig_churn.pdf", "above")

# 5. Missing entries per mode, no churn (step 2)
fig, ax = plt.subplots(figsize=(W, H))
mode_curves(ax, "", 4, 30, 0.5)
ax.set_ylim(bottom=0.5)
ax.set_xlabel("Gossip cycle")
ax.set_ylabel("Missing entries (sum over nodes)")
finish(fig, ax, "fig_missing.pdf", "above")

# 6. Traffic per cycle per mode (step 2)
fig, ax = plt.subplots(figsize=(W, H))
mode_curves(ax, "", 5, 59, 1e5)
ax.set_ylim(bottom=1e5)
ax.set_xlabel("Gossip cycle")
ax.set_ylabel("Bytes per cycle")
finish(fig, ax, "fig_traffic.pdf", "above")
