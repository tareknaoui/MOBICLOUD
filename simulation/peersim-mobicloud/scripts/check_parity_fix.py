#!/usr/bin/env python3
"""Verification du correctif ParityPolicy (branche fix/parity-availability).

Compare, sur les traces de l'etape 5 (baselines_sim.py), trois facons d'alimenter ParityPolicy :
  mobi_noisy  score proxy qui sature a 1 (comportement de l'application avant correctif)
  mobi_hist   disponibilite observee, placement sur les mieux classes (recommandation etape 5)
  mobi_fix    correctif applique : disponibilite observee bornee a 0.99, marge 0.025,
              placement pondere avec repli sur les mieux classes

Usage (depuis simulation/peersim-mobicloud) :
  python scripts/check_parity_fix.py [--seeds 10] [--jobs 6]
Sortie : results/parity_fix/summary.json et un tableau sur la sortie standard.
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baselines_sim as bs  # noqa: E402

SCHEMES = ["mobi_noisy", "mobi_hist", "mobi_fix"]
CONFIGS = [(d, c) for d in ["bimodal", "uniform", "beta"] for c in [0.01, 0.05, 0.10]]
N = 100
OUT = Path(__file__).resolve().parent.parent / "results" / "parity_fix"


def one(args):
    d, c, seed = args
    tr = bs.make_trace(d, c, N, seed)
    return d, c, seed, {s: bs.run_scheme(s, tr, N, seed) for s in SCHEMES}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    jobs = [(d, c, s) for d, c in CONFIGS for s in range(1, a.seeds + 1)]
    res = {}
    with ProcessPoolExecutor(a.jobs) as ex:
        for d, c, seed, r in ex.map(one, jobs):
            res.setdefault(f"{d}-c{int(round(c * 100)):02d}", []).append(r)

    summary = {}
    print(f"{'config':<14}{'schema':<12}{'stockage x':>11}{'indispo %':>11}{'perdus %':>10}"
          f"{'graines+pertes':>16}{'charge top10 %':>16}")
    for cfg in sorted(res):
        runs = res[cfg]
        summary[cfg] = {}
        for s in SCHEMES:
            vals = [r[s] for r in runs]
            row = dict(
                overhead=float(np.mean([v["overhead"] for v in vals])),
                unavail_pct=100 * float(np.mean([v["unavail"] for v in vals])),
                lost_pct=float(np.mean([v["lost_pct"] for v in vals])),
                lost_seeds=int(sum(v["lost_pct"] > 0 for v in vals)),
                load_top10_pct=100 * float(np.mean([v["load_top10"] for v in vals])),
                seeds=len(vals),
            )
            summary[cfg][s] = row
            print(f"{cfg:<14}{s:<12}{row['overhead']:>11.2f}{row['unavail_pct']:>11.3f}"
                  f"{row['lost_pct']:>10.2f}{row['lost_seeds']:>11}/{row['seeds']:<4}"
                  f"{row['load_top10_pct']:>16.1f}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
