#!/usr/bin/env python3
"""Step 5 analysis (R2-1).

Part A: storage baselines (results/baselines, from baselines_sim.py).
Part B: index maintenance, MobiCloud Bloom gossip (measured in step 2, results/bloom) versus
        a Chord ring (protocol accounting, same period and same message header).

Writes results/baselines/metrics.json, French figures in results/figures/etape5 and English
paper figures in paper_figures.
"""
import glob
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze_bloom import ci

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results" / "baselines"
FIG = ROOT / "results" / "figures" / "etape5"
PAP = ROOT / "paper_figures"
FIG.mkdir(parents=True, exist_ok=True)

SCHEMES = ["rep3", "past", "dhash", "rs42", "mobi_oracle", "mobi_hist", "mobi_noisy"]
LAB = {
    "fr": {"rep3": "Réplication ×3 (aléatoire)", "past": "PAST (réplication ×3, DHT)",
           "dhash": "DHash (codage 7 sur 14, DHT)", "rs42": "RS(4,2) fixe (aléatoire)",
           "mobi_oracle": "MobiCloud, score parfait", "mobi_hist": "MobiCloud, score observé",
           "mobi_noisy": "MobiCloud, score bruité saturant"},
    "en": {"rep3": "Replication ×3 (random)", "past": "PAST (replication ×3, DHT)",
           "dhash": "DHash (erasure 7-of-14, DHT)", "rs42": "Fixed RS(4,2) (random)",
           "mobi_oracle": "MobiCloud, exact score", "mobi_hist": "MobiCloud, observed score",
           "mobi_noisy": "MobiCloud, noisy saturating score"},
}
COL = {"rep3": "#555555", "past": "#7b4fc9", "dhash": "#c0392b", "rs42": "#e07b1a",
       "mobi_oracle": "#2a6fdb", "mobi_hist": "#2a9d6f", "mobi_noisy": "#8fb3e8"}
MARK = {"rep3": "s", "past": "D", "dhash": "^", "rs42": "v", "mobi_oracle": "o", "mobi_hist": "o",
        "mobi_noisy": "o"}
KEYS = ["unavail", "files_hit", "episodes_per_file", "lost_pct", "overhead", "repair_mb_day",
        "migr_mb_day", "traffic_mb_day", "tx_max_day", "rx_max_day", "tx_mean_day", "rx_mean_day",
        "load_top10", "load_max_mb", "lookup_hops"]

# ---------------------------------------------------------------- Part B constants
MSG_HEADER, NODE_REF = 120, 30          # bytes (MSG_HEADER as in MobiCloudGossipDht)
HOP_MS = 175.0                          # mean one-way latency, 50-300 ms as in step 3


def part_a():
    A = {}
    for d in sorted(p for p in RES.iterdir() if p.is_dir()):
        runs = [json.loads(Path(f).read_text(encoding="utf-8")) for f in sorted(glob.glob(str(d / "seed-*.json")))]
        if not runs:
            continue
        A[d.name] = {"seeds": len(runs),
                     "mean_online": ci([r["_cfg"]["mean_online"] for r in runs]),
                     "departures": ci([r["_cfg"]["departures"] for r in runs])}
        for s in SCHEMES:
            A[d.name][s] = {k: ci([r[s][k] for r in runs]) for k in KEYS}
            A[d.name][s]["zero_unavail_seeds"] = sum(1 for r in runs if r[s]["unavail"] == 0)
            A[d.name][s]["lost_seeds"] = sum(1 for r in runs if r[s]["lost_pct"] > 0)
    return A


def part_b():
    D = json.loads((ROOT / "results" / "bloom" / "metrics.json").read_text(encoding="utf-8"))
    B = {}
    for n in [100, 1000, 5000]:
        m = D[f"bloom-salt-ae-{n}"]
        g_bytes = m["steady"]["mean"] / n                  # per node per cycle (2 s)
        # steady state: 1 message per exchange (Bloom), 3 on anti-entropy rounds (1 in 10)
        g_msgs = 2 * (0.9 * 1 + 0.1 * 3)
        h = 0.5 * math.log2(n)
        size = MSG_HEADER + NODE_REF
        c_msgs = 2 + 1 + 2 + (h + 1)                       # stabilize, notify, check_pred, fix_finger
        c_bytes = c_msgs * size
        l_msgs = h + 1
        B[n] = dict(gossip_bytes=g_bytes, gossip_msgs=g_msgs, chord_bytes=c_bytes, chord_msgs=c_msgs,
                    lookup_msgs=l_msgs, lookup_bytes=l_msgs * size, hops=h,
                    lookup_ms=(h + 1) * HOP_MS,
                    lookups_to_match_bytes=(g_bytes - c_bytes) / (l_msgs * size),
                    msg_equiv_bytes=(g_bytes - c_bytes) / (c_msgs - g_msgs))
    return B


def setup(lang, h=4.2):
    if lang == "en":
        plt.rcParams.update({"xtick.labelsize": 11, "ytick.labelsize": 11, "axes.labelsize": 12,
                             "legend.fontsize": 10, "pdf.fonttype": 42})
        return plt.subplots(figsize=(8.0, h))
    plt.rcParams.update({"xtick.labelsize": 9, "ytick.labelsize": 9, "axes.labelsize": 10, "legend.fontsize": 8})
    return plt.subplots(figsize=(7, 3.9))


def save(fig, name, lang):
    fig.tight_layout()
    if lang == "fr":
        fig.savefig(FIG / f"{name}.png", dpi=200)
    else:
        fig.savefig(PAP / f"fig_{name}.pdf", format="pdf")
    plt.close(fig)


FLOOR = 1e-5


def fig_tradeoff(A, lang, cfg="bimodal-c05-n100"):
    fig, ax = setup(lang)
    for s in SCHEMES:
        m = A[cfg][s]
        x, y = m["overhead"]["mean"], max(m["unavail"]["mean"], FLOOR)
        ylo, yhi = max(m["unavail"]["lo"], FLOOR), max(m["unavail"]["hi"], FLOOR)
        ax.errorbar([x], [y], yerr=[[y - ylo], [yhi - y]], fmt=MARK[s], color=COL[s], ms=8, capsize=3,
                    label=LAB[lang][s])
    ax.axhline(1e-3, color="#999", ls=":", lw=1)
    ax.text(3.05, 1.1e-3, "0,999" if lang == "fr" else "0.999", fontsize=8, color="#666")
    ax.set_yscale("log")
    ax.set_ylim(FLOOR * 0.7, 0.5)
    ax.set_xlim(1.2, 3.3)
    ax.set_xlabel("Surcoût de stockage (×)" if lang == "fr" else "Storage overhead (×)")
    ax.set_ylabel("Indisponibilité (fraction du temps)" if lang == "fr" else "Unavailability (fraction of time)")
    ax.grid(alpha=0.3, which="major"); ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.02, 1, 0.2), mode="expand", ncol=2)
    save(fig, "baselines_tradeoff", lang)


def fig_churn(A, lang, key, ylab, name, log, dist="bimodal"):
    fig, ax = setup(lang)
    ch = [1, 5, 10]
    for s in SCHEMES:
        ms = [A[f"{dist}-c{c:02d}-n100"][s][key] for c in ch]
        y = [max(m["mean"], FLOOR) if log else m["mean"] for m in ms]
        ax.plot(ch, y, "-" + MARK[s], color=COL[s], label=LAB[lang][s], lw=1.6, ms=6)
        ax.fill_between(ch, [max(m["lo"], FLOOR) if log else m["lo"] for m in ms],
                        [max(m["hi"], FLOOR) if log else m["hi"] for m in ms], color=COL[s], alpha=0.15, lw=0)
    if log:
        ax.set_yscale("log")
        ax.set_ylim(FLOOR * 0.7, 1)
        ax.axhline(1e-3, color="#999", ls=":", lw=1)
    ax.set_xticks(ch)
    ax.set_xlabel("Départs définitifs (% des nœuds par jour)" if lang == "fr" else "Permanent departures (% of nodes per day)")
    ax.set_ylabel(ylab[lang])
    ax.grid(alpha=0.3, which="major"); ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.02, 1, 0.2), mode="expand", ncol=2)
    save(fig, name, lang)


def fig_index(B, lang):
    fig, axes = plt.subplots(1, 2, figsize=(8.0, 3.6) if lang == "en" else (7, 3.2))
    ns = [100, 1000, 5000]
    x = range(len(ns))
    w = 0.38
    gl = "Gossip Bloom (MobiCloud)" if lang == "en" else "Gossip Bloom (MobiCloud)"
    cl = "Chord maintenance" if lang == "en" else "Maintenance Chord"
    for ax, (gk, ck, yl) in zip(axes, [("gossip_msgs", "chord_msgs",
                                        {"fr": "Messages par nœud et par période", "en": "Messages per node per period"}),
                                       ("gossip_bytes", "chord_bytes",
                                        {"fr": "Octets par nœud et par période", "en": "Bytes per node per period"})]):
        ax.bar([i - w / 2 for i in x], [B[n][gk] for n in ns], w, color="#2a6fdb", label=gl)
        ax.bar([i + w / 2 for i in x], [B[n][ck] for n in ns], w, color="#c0392b", label=cl)
        ax.set_xticks(list(x), [f"N = {n:,}".replace(",", " " if lang == "fr" else ",") for n in ns])
        ax.set_ylabel(yl[lang])
        ax.grid(alpha=0.3, axis="y"); ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(frameon=False, loc="upper left")
    save(fig, "index_cost", lang)


def main():
    A, B = part_a(), part_b()
    (RES / "metrics.json").write_text(json.dumps(dict(storage=A, index={str(k): v for k, v in B.items()}), indent=1),
                                      encoding="utf-8")
    for cfg, M in A.items():
        print(f"== {cfg} seeds={M['seeds']} online={M['mean_online']['mean']:.3f} dep={M['departures']['mean']:.0f}")
        for s in SCHEMES:
            m = M[s]
            print(f"  {s:12s} unav={m['unavail']['mean']:.5f}[{m['unavail']['lo']:.5f},{m['unavail']['hi']:.5f}] "
                  f"zero={m['zero_unavail_seeds']} hit={m['files_hit']['mean']:.2f} lost={m['lost_pct']['mean']:.2f}%({m['lost_seeds']}) "
                  f"ovh={m['overhead']['mean']:.2f} traf={m['traffic_mb_day']['mean']:.2f} migr={m['migr_mb_day']['mean']:.2f} "
                  f"txmax={m['tx_max_day']['mean']:.1f} top10={m['load_top10']['mean']:.2f} hops={m['lookup_hops']['mean']:.1f}")
    for n, b in B.items():
        print(n, {k: round(v, 2) for k, v in b.items()})
    for lang in ["fr", "en"]:
        fig_tradeoff(A, lang)
        fig_churn(A, lang, "unavail", {"fr": "Indisponibilité (fraction du temps)", "en": "Unavailability (fraction of time)"},
                  "baselines_churn", True)
        fig_churn(A, lang, "traffic_mb_day", {"fr": "Trafic de réparation (Mo par nœud et par jour)",
                                              "en": "Repair traffic (MB per node per day)"}, "baselines_traffic", False)
        fig_index(B, lang)


if __name__ == "__main__":
    main()
