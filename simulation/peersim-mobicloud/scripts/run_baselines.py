#!/usr/bin/env python3
"""Run the step-5 storage baselines (baselines_sim.py) over all configurations and 30 seeds.

Output: results/baselines/<dist>-c<churn>-n<n>/seed-NN.json
Usage (from simulation/peersim-mobicloud): python scripts/run_baselines.py [--seeds 30] [--jobs 6]
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "baselines"
SIM = ROOT / "scripts" / "baselines_sim.py"

CONFIGS = [(d, c, 100) for d in ["uniform", "bimodal", "beta"] for c in [0.01, 0.05, 0.10]]
CONFIGS += [("bimodal", 0.05, 30), ("bimodal", 0.05, 300)]


def name(d, c, n):
    return f"{d}-c{int(round(c * 100)):02d}-n{n}"


def job(args):
    d, c, n, s = args
    out = OUT / name(d, c, n) / f"seed-{s:02d}.json"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([sys.executable, str(SIM), str(out), d, str(c), str(n), str(s)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{out}: {r.stderr[-600:]}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    a = ap.parse_args()
    jobs = [(d, c, n, s) for (d, c, n) in CONFIGS for s in range(1, a.seeds + 1)]
    with ThreadPoolExecutor(a.jobs) as ex:
        for i, p in enumerate(ex.map(job, jobs), 1):
            if i % 30 == 0:
                print(f"{i}/{len(jobs)} {p.parent.name}", flush=True)
    print("done", len(jobs))


if __name__ == "__main__":
    main()
