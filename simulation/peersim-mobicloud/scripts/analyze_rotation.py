#!/usr/bin/env python3
"""Step 6 analysis (R2-3): super-peer rotation. Reads results/rotation, writes metrics.json,
French figures in results/figures/etape6 and English paper figures in paper_figures."""
import glob
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from analyze_bloom import ci

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results" / "rotation"
FIG = ROOT / "results" / "figures" / "etape6"
PAP = ROOT / "paper_figures"
FIG.mkdir(parents=True, exist_ok=True)

POL = ["none", "naive", "cooldown", "soft"]
LAB = {"fr": {"none": "Sans rotation", "naive": "Mandat naïf (sans retrait)",
              "cooldown": "Ancien cooldown strict (5 min)", "soft": "Règle actuelle (retrait souple)"},
       "en": {"none": "No rotation", "naive": "Naive mandate (no yield)",
              "cooldown": "Former hard cooldown (5 min)", "soft": "Current rule (soft yield)"}}
COL = {"none": "#999999", "naive": "#e07b1a", "cooldown": "#7b4fc9", "soft": "#2a9d6f"}
KEYS = ["jain", "max_share", "no_sp", "elections_per_h", "handovers_per_h", "reelect_rate",
        "distinct_per_day", "sp_mean_battery", "lowbat_share", "sp_deaths"]
NODE_COL = ["#2a6fdb", "#e07b1a", "#2a9d6f", "#c0392b", "#7b4fc9", "#8c564b", "#e377c2", "#7f7f7f",
            "#bcbd22", "#17becf"]


def load():
    A = {}
    for d in sorted(p for p in RES.iterdir() if p.is_dir()):
        runs = [json.loads(Path(f).read_text(encoding="utf-8")) for f in sorted(glob.glob(str(d / "seed-*.json")))]
        if not runs:
            continue
        A[d.name] = {"seeds": len(runs)}
        for p in POL:
            A[d.name][p] = {k: ci([r[p][k] for r in runs]) for k in KEYS}
            n = len(runs[0][p]["share_sorted"])
            A[d.name][p]["share_rank"] = [sum(r[p]["share_sorted"][i] for r in runs) / len(runs) for i in range(n)]
    return A


def setup(lang, h=4.2):
    if lang == "en":
        plt.rcParams.update({"xtick.labelsize": 11, "ytick.labelsize": 11, "axes.labelsize": 12,
                             "legend.fontsize": 10, "pdf.fonttype": 42})
        return plt.subplots(figsize=(8.0, h))
    plt.rcParams.update({"xtick.labelsize": 9, "ytick.labelsize": 9, "axes.labelsize": 10, "legend.fontsize": 8})
    return plt.subplots(figsize=(7, 3.8))


def save(fig, name, lang):
    fig.tight_layout()
    if lang == "fr":
        fig.savefig(FIG / f"{name}.png", dpi=200)
    else:
        fig.savefig(PAP / f"fig_{name}.pdf", format="pdf")
    plt.close(fig)


def style(ax):
    ax.grid(alpha=0.3, which="major")
    ax.spines[["top", "right"]].set_visible(False)


def fig_fairness(A, lang, env="realistic"):
    fig, ax = setup(lang)
    ns = [3, 5, 10]
    for p in POL:
        ms = [A[f"{env}-n{n}-x3"][p]["jain"] for n in ns]
        ax.errorbar(ns, [m["mean"] for m in ms], yerr=[[m["mean"] - m["lo"] for m in ms], [m["hi"] - m["mean"] for m in ms]],
                    fmt="-o", color=COL[p], capsize=3, lw=1.8, label=LAB[lang][p])
    ax.set_xticks(ns)
    ax.set_ylim(0.4, 1.02)
    ax.set_xlabel("Taille du cluster (nœuds)" if lang == "fr" else "Cluster size (nodes)")
    ax.set_ylabel("Équité du rôle (indice de Jain)" if lang == "fr" else "Duty fairness (Jain index)")
    style(ax)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.02, 1, 0.2), mode="expand", ncol=2)
    save(fig, "rotation_fairness", lang)


def fig_reelect(A, lang):
    fig, ax = setup(lang)
    envs = ["stable", "realistic", "volatile"]
    el = {"fr": ["Liens stables", "Liens réalistes", "Liens instables"], "en": ["Stable links", "Realistic links", "Volatile links"]}
    w = 0.25
    for j, p in enumerate(["naive", "cooldown", "soft"]):
        ms = [A[f"{e}-n5-x3"][p]["reelect_rate"] for e in envs]
        x = [i + (j - 1) * w for i in range(3)]
        ax.bar(x, [100 * m["mean"] for m in ms], w, color=COL[p], label=LAB[lang][p],
               yerr=[[100 * (m["mean"] - m["lo"]) for m in ms], [100 * (m["hi"] - m["mean"]) for m in ms]], capsize=3)
    ax.set_xticks(range(3), el[lang])
    ax.set_ylabel("Réélection du sortant (% des fins de mandat)" if lang == "fr"
                  else "Outgoing coordinator re-elected (% of expiries)")
    style(ax)
    ax.legend(frameon=False, loc="upper right")
    save(fig, "rotation_reelect", lang)


def fig_timeline(lang, cfg="realistic-n5-x3", seed=1, hours=24):
    r = json.loads((RES / cfg / f"seed-{seed:02d}.json").read_text(encoding="utf-8"))
    fig, ax = setup(lang, 3.4)
    end = hours * 3600
    for row, p in enumerate(reversed(POL)):
        tl = [e for e in r[p]["timeline"] if e[0] < end]
        for k, (t0, who) in enumerate(tl):
            t1 = tl[k + 1][0] if k + 1 < len(tl) else end
            ax.barh(row, (t1 - t0) / 3600, left=t0 / 3600, height=0.7, color=NODE_COL[who % 10], lw=0)
    ax.set_yticks(range(len(POL)), [LAB[lang][p] for p in reversed(POL)])
    ax.set_xlim(0, hours)
    ax.set_xticks(range(0, hours + 1, 3))
    ax.set_xlabel("Heure" if lang == "fr" else "Hour")
    ax.spines[["top", "right"]].set_visible(False)
    n = int(cfg.split("-n")[1].split("-")[0])
    ax.legend(handles=[Patch(color=NODE_COL[i], label=(f"Nœud {i + 1}" if lang == "fr" else f"Node {i + 1}")) for i in range(n)],
              frameon=False, loc="lower left", bbox_to_anchor=(0, 1.02, 1, 0.2), mode="expand", ncol=n)
    save(fig, "rotation_timeline", lang)


def main():
    A = load()
    (RES / "metrics.json").write_text(json.dumps(A, indent=1), encoding="utf-8")
    for cfg, M in A.items():
        print(f"== {cfg} seeds={M['seeds']}")
        for p in POL:
            m = M[p]
            print(f"  {p:9s} jain={m['jain']['mean']:.3f}[{m['jain']['lo']:.3f},{m['jain']['hi']:.3f}] max={m['max_share']['mean']:.2f} "
                  f"noSP={100 * m['no_sp']['mean']:.2f}% el/h={m['elections_per_h']['mean']:.2f} reel={100 * m['reelect_rate']['mean']:.1f}% "
                  f"dist/day={m['distinct_per_day']['mean']:.1f} spbat={m['sp_mean_battery']['mean']:.0f} "
                  f"low={100 * m['lowbat_share']['mean']:.2f}% deaths={m['sp_deaths']['mean']:.2f} ranks={[round(x, 2) for x in m['share_rank']]}")
    for lang in ["fr", "en"]:
        fig_fairness(A, lang)
        fig_reelect(A, lang)
        fig_timeline(lang)


if __name__ == "__main__":
    main()
