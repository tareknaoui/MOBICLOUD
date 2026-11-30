#!/usr/bin/env python3
"""Step 4 analysis (R2-8): does the fan-out ranking 2 > 3 > 5 and the half-life ratio
depend on the postulated energy costs?

Half-life t50 = first cycle where fewer than 50 % of the nodes are alive (same definition as step 1).
Reads results/energy/<config>/seed-*.csv, writes results/energy/metrics.json,
French report figures in results/figures/etape4 and English paper figures in paper_figures.
"""
import glob
import json
import math
import re
import statistics as st
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze_bloom import ci

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results" / "energy"
FIG = ROOT / "results" / "figures" / "etape4"
PAP = ROOT / "paper_figures"
FIG.mkdir(parents=True, exist_ok=True)
FANOUTS = [2, 3, 5]
GRID = [0.1, 0.2, 0.5, 1.0, 2.0]


def seeds(cfg):
    return [[[float(v) for v in l.split(";")] for l in open(p, encoding="utf-8") if l.strip()]
            for p in sorted(glob.glob(str(RES / cfg / "seed-*.csv")))]


def t_below(rows, frac):
    n = rows[0][4]
    return next((r[0] for r in rows if r[2] < frac * n), float("nan"))


def costs(cfg):
    txt = (ROOT / "config" / "energy" / f"{cfg}.txt").read_text(encoding="utf-8")
    g = lambda k: float(re.search(rf"^protocol\.battery\.{k}\s+(\S+)", txt, re.M).group(1))
    return g("costPerSend"), g("costPerReceive"), g("costPerCycle")


def family(prefix):
    """{fan-out: {seed index: t50}} for one cost setting, plus per-seed ranking checks."""
    T50, T10 = {}, {}
    for f in FANOUTS:
        R = seeds(f"{prefix}-f{f}")
        T50[f] = [t_below(r, 0.5) for r in R]
        T10[f] = [t_below(r, 0.9) for r in R]
    n = min(len(v) for v in T50.values())
    rank_ok = sum(1 for i in range(n) if T50[2][i] > T50[3][i] > T50[5][i])
    rank10_ok = sum(1 for i in range(n) if T10[2][i] > T10[3][i] > T10[5][i])
    s, r, b = costs(f"{prefix}-f2")
    r25 = [T50[2][i] / T50[5][i] for i in range(n)]
    r23 = [T50[2][i] / T50[3][i] for i in range(n)]
    return dict(prefix=prefix, send=s, recv=r, idle=b, txrx=s / r, seeds=n,
                t50={f: ci(T50[f]) for f in FANOUTS}, t10={f: ci(T10[f]) for f in FANOUTS},
                ratio25=ci(r25), ratio23=ci(r23), rank_ok=rank_ok, rank10_ok=rank10_ok,
                min_gap=min(min(T50[2][i] - T50[3][i], T50[3][i] - T50[5][i]) for i in range(n)))


def fmt(x):
    return f"{x:.4f}".rstrip("0").rstrip(".")


def main():
    M = {"grid": [], "ratio": [], "idle": []}
    for s in GRID:
        for r in GRID:
            M["grid"].append(family(f"grid-s{fmt(s)}-r{fmt(r)}"))
    for q in [0.1, 0.25, 0.5, 1.0, 5 / 3, 2.5, 4.0, 10.0]:
        M["ratio"].append(family(f"ratio-{fmt(q)}"))
    M["idle"].append(next(m for m in M["ratio"] if abs(m["txrx"] - 5 / 3) < 1e-6) | {"idle": 0.0})
    for b in [0.4, 0.8, 1.6, 4.0]:
        M["idle"].append(family(f"idle-{fmt(b)}"))
    (RES / "metrics.json").write_text(json.dumps(M, indent=1), encoding="utf-8")

    for k in ["grid", "ratio", "idle"]:
        for m in M[k]:
            print(f"{m['prefix']:22s} tx/rx={m['txrx']:6.2f} idle={m['idle']:.1f} "
                  + " ".join(f"t50(f{f})={m['t50'][f]['mean']:7.1f}" for f in FANOUTS)
                  + f"  2/5={m['ratio25']['mean']:.3f}[{m['ratio25']['lo']:.3f},{m['ratio25']['hi']:.3f}]"
                  f" 2/3={m['ratio23']['mean']:.3f} rank={m['rank_ok']}/{m['seeds']} rank10={m['rank10_ok']}/{m['seeds']}"
                  f" mingap={m['min_gap']:.0f}")
    allg = M["grid"] + M["ratio"]
    print("ALL ranking ok:", sum(m["rank_ok"] for m in allg), "/", sum(m["seeds"] for m in allg))
    print("ratio25 range:", min(m["ratio25"]["mean"] for m in allg), max(m["ratio25"]["mean"] for m in allg))
    print("ratio23 range:", min(m["ratio23"]["mean"] for m in allg), max(m["ratio23"]["mean"] for m in allg))

    for lang in ["fr", "en"]:
        fig_ratio(M, lang)
        fig_idle(M, lang)
        fig_heat(M, lang)


L = {
    "fr": dict(x_ratio="Rapport coût d'émission / coût de réception (échelle log)",
               y_ratio="Rapport des demi-vies", grid="grille 0,1–2 % (25 couples)",
               sweep="coût total fixé à 0,8 %", base="valeurs postulées (0,5 / 0,3)",
               x_idle="Coût fixe par cycle / coût d'un échange (émission + réception)",
               y_idle="Rapport des demi-vies", model="modèle analytique",
               heat_x="Coût de réception (% par message)", heat_y="Coût d'émission (% par message)",
               cbar="demi-vie φ = 2 / demi-vie φ = 5"),
    "en": dict(x_ratio="Transmit / receive cost ratio (log scale)",
               y_ratio="Half-life ratio", grid="grid 0.1–2 % (25 pairs)",
               sweep="total cost fixed at 0.8 %", base="postulated values (0.5 / 0.3)",
               x_idle="Fixed cost per cycle / cost of one exchange (transmit + receive)",
               y_idle="Half-life ratio", model="analytical model",
               heat_x="Receive cost (% per message)", heat_y="Transmit cost (% per message)",
               cbar="half-life φ = 2 / half-life φ = 5"),
}


def save(fig, name, lang):
    if lang == "fr":
        fig.savefig(FIG / f"{name}.png", dpi=200)
    else:
        fig.savefig(PAP / f"fig_{name}.pdf", format="pdf")
    plt.close(fig)


def setup(lang):
    if lang == "en":
        plt.rcParams.update({"xtick.labelsize": 11, "ytick.labelsize": 11, "axes.labelsize": 12,
                             "legend.fontsize": 10, "pdf.fonttype": 42})
        return plt.subplots(figsize=(8.0, 4.2))
    plt.rcParams.update({"xtick.labelsize": 9, "ytick.labelsize": 9, "axes.labelsize": 10,
                         "legend.fontsize": 8})
    return plt.subplots(figsize=(7, 3.8))


def style(ax):
    ax.grid(alpha=0.3, which="major")
    ax.spines[["top", "right"]].set_visible(False)


def fig_ratio(M, lang):
    t = L[lang]
    fig, ax = setup(lang)
    for key, lab, col in [("ratio25", "φ = 2 / φ = 5", "#2a6fdb"), ("ratio23", "φ = 2 / φ = 3", "#e07b1a")]:
        g = sorted(M["grid"], key=lambda m: m["txrx"])
        ax.scatter([m["txrx"] for m in g], [m[key]["mean"] for m in g], s=22, color=col, alpha=0.55,
                   label=f"{lab}, {t['grid']}")
        sw = sorted(M["ratio"], key=lambda m: m["txrx"])
        ax.plot([m["txrx"] for m in sw], [m[key]["mean"] for m in sw], "-", color=col, lw=1.8,
                label=f"{lab}, {t['sweep']}")
        ax.fill_between([m["txrx"] for m in sw], [m[key]["lo"] for m in sw], [m[key]["hi"] for m in sw],
                        color=col, alpha=0.25, lw=0)
    ax.axhline(2.5, color="#2a6fdb", ls=":", lw=1)
    ax.axhline(1.5, color="#e07b1a", ls=":", lw=1)
    ax.axhline(1.0, color="#999", lw=0.8)
    ax.axvline(5 / 3, color="#555", ls="--", lw=1, label=t["base"])
    ax.set_xscale("log")
    ax.set_ylim(0.8, 3.2)
    ax.set_xlabel(t["x_ratio"]); ax.set_ylabel(t["y_ratio"])
    style(ax)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.02, 1, 0.2), mode="expand", ncol=2)
    fig.tight_layout()
    save(fig, "energy_ratio", lang)


def fig_idle(M, lang):
    t = L[lang]
    fig, ax = setup(lang)
    I = sorted(M["idle"], key=lambda m: m["idle"])
    x = [m["idle"] / 0.8 for m in I]
    for key, lab, col, a, b in [("ratio25", "φ = 2 / φ = 5", "#2a6fdb", 5, 2),
                                ("ratio23", "φ = 2 / φ = 3", "#e07b1a", 3, 2)]:
        ax.errorbar(x, [m[key]["mean"] for m in I],
                    yerr=[[m[key]["mean"] - m[key]["lo"] for m in I], [m[key]["hi"] - m[key]["mean"] for m in I]],
                    fmt="o", color=col, capsize=3, label=lab)
        xs = [i / 20 for i in range(0, 106)]
        ax.plot(xs, [(u + a) / (u + b) for u in xs], ":", color=col, lw=1.2,
                label=f"{lab}, {t['model']}")
    ax.axhline(1.0, color="#999", lw=0.8)
    ax.set_ylim(0.8, 3.0)
    ax.set_xlabel(t["x_idle"]); ax.set_ylabel(t["y_idle"])
    style(ax)
    ax.legend(frameon=False, loc="upper right", ncol=2)
    fig.tight_layout()
    save(fig, "energy_idle", lang)


def fig_heat(M, lang):
    t = L[lang]
    fig, ax = setup(lang)
    n = len(GRID)
    Z = [[next(m for m in M["grid"] if m["send"] == s and m["recv"] == r)["ratio25"]["mean"] for r in GRID]
         for s in GRID]
    # pcolormesh (not imshow) so the cells are vector paths in the PDF
    edges = [i - 0.5 for i in range(n + 1)]
    im = ax.pcolormesh(edges, edges, Z, cmap="Blues", vmin=1.0, vmax=3.0, edgecolors="white", linewidth=0.5)
    for i in range(n):
        for j in range(n):
            ax.text(j, i, f"{Z[i][j]:.2f}".replace(".", "," if lang == "fr" else "."),
                    ha="center", va="center", fontsize=9, color="black")
    lab = [f"{g:g}".replace(".", "," if lang == "fr" else ".") for g in GRID]
    ax.set_xticks(range(n), lab); ax.set_yticks(range(n), lab)
    ax.set_xlabel(t["heat_x"]); ax.set_ylabel(t["heat_y"])
    cb = fig.colorbar(im, ax=ax, label=t["cbar"])
    cb.solids.set_rasterized(False)
    fig.tight_layout()
    save(fig, "energy_heatmap", lang)


if __name__ == "__main__":
    main()
