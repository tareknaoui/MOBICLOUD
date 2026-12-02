#!/usr/bin/env python3
"""Run the step-5 storage baselines (rotation_sim.py) over all configurations and 30 seeds.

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
OUT = ROOT / "results" / "rotation"
SIM = ROOT / "scripts" / "rotation_sim.py"

CONFIGS = [(e, n, 3) for e in ["stable", "realistic", "volatile"] for n in [3, 5, 10]]
CONFIGS += [("realistic", 3, 8), ("realistic", 5, 8)]


def name(e, n, x):
    return f"{e}-n{n}-x{x}"


def job(args):
    e, n, x, s = args
    out = OUT / name(e, n, x) / f"seed-{s:02d}.json"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([sys.executable, str(SIM), str(out), e, str(n), str(x), str(s)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{out}: {r.stderr[-600:]}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    a = ap.parse_args()
    jobs = [(e, n, x, s) for (e, n, x) in CONFIGS for s in range(1, a.seeds + 1)]
    with ThreadPoolExecutor(a.jobs) as ex:
        for i, p in enumerate(ex.map(job, jobs), 1):
            if i % 30 == 0:
                print(f"{i}/{len(jobs)} {p.parent.name}", flush=True)
    print("done", len(jobs))


if __name__ == "__main__":
    main()
