#!/usr/bin/env python3
"""Run PeerSim configurations over several seeds and aggregate the results.

Answers reviewers R1-4 / R2-7 (single fixed seed, no uncertainty).

For every config and every seed s in 1..N, runs
    java peersim.Simulator <config> random.seed=<s>
keeps only the CSV lines printed by the observers, and writes
    results/multiseed/<config>/seed-<s>.csv          (raw, '.' decimals)
    results/multiseed/<config>/per-cycle.csv         (mean, sd, CI95, median, IQR per column)
    results/multiseed/summary.csv                    (one row per config, key metric across seeds)

Usage (from simulation/peersim-mobicloud):
    javac -cp "lib/*" -d build src/*.java
    python scripts/run_multiseed.py --seeds 30 config/mobicloud-1000.txt ...
    python scripts/run_multiseed.py --seeds 30 --all
"""
import argparse
import csv
import os
import re
import statistics as st
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEP = ";" if os.name == "nt" else ":"
CP = SEP.join(str(ROOT / p) for p in
              ["lib/peersim-1.0.5.jar", "lib/jep-2.3.0.jar", "lib/djep-1.0.0.jar", "build"])
LINE = re.compile(r"^\d+;")

# Column names per observer (first column is always the cycle).
COLUMNS = {
    "ConvergenceObserver": ["cycle", "avg_dht", "converged", "alive"],
    "BullyObserver": ["cycle", "superpeers", "max_score", "total"],
    "BatteryObserver": ["cycle", "avg_battery", "alive", "dead_battery", "total"],
    "GossipObserver": ["cycle", "avg_dht", "converged", "alive", "missing", "bytes_cycle",
                       "entries_cycle", "rounds_cycle", "bytes_total"],
    "BullyCoverageObserver": ["cycle", "superpeers", "covered", "alive", "orphans"],
}

# Two-sided Student t quantiles at 97.5 % for df = n - 1.
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
        8: 2.306, 9: 2.262, 10: 2.228, 14: 2.145, 19: 2.093, 24: 2.064,
        29: 2.045, 39: 2.023, 49: 2.010, 99: 1.984}


def t975(df):
    keys = sorted(k for k in T975 if k <= df)
    return T975[keys[-1]] if keys else T975[1]


def observer_of(config):
    text = config.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"^control\.observer\s+mobicloud\.(\w+)", text, re.M)
    return m.group(1) if m else "ConvergenceObserver"


def run_one(config, seed, outdir):
    out = outdir / f"seed-{seed:02d}.csv"
    proc = subprocess.run(
        ["java", "-cp", CP, "peersim.Simulator", str(config), f"random.seed={seed}"],
        capture_output=True, text=True, cwd=ROOT)
    rows = [l.strip().replace(",", ".") for l in proc.stdout.splitlines() if LINE.match(l.strip())]
    if not rows:
        raise RuntimeError(f"{config.name} seed {seed}: no output\n{proc.stderr[-800:]}")
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return [[float(x) for x in r.split(";")] for r in rows]


def describe(values):
    n = len(values)
    mean = st.fmean(values)
    sd = st.stdev(values) if n > 1 else 0.0
    half = t975(n - 1) * sd / n ** 0.5 if n > 1 else 0.0
    q = st.quantiles(values, n=4, method="inclusive") if n > 1 else [values[0]] * 3
    return dict(n=n, mean=mean, sd=sd, ci_low=mean - half, ci_high=mean + half,
                median=q[1], q1=q[0], q3=q[2], min=min(values), max=max(values))


def key_metric(observer, runs):
    """Scalar per seed used in summary.csv."""
    vals = []
    for rows in runs:
        if observer in ("ConvergenceObserver", "GossipObserver"):
            # first cycle where every alive node holds the full DHT
            hit = next((r[0] for r in rows if r[3] > 0 and r[2] >= r[3]), float("nan"))
            vals.append(hit)
        elif observer == "BatteryObserver":
            last = rows[-1]
            vals.append(100.0 * last[2] / last[4])  # % nodes still alive at the end
        elif observer == "BullyObserver":
            # cycles with no super-peer (election gap), after cycle 0
            vals.append(sum(1 for r in rows[1:] if r[1] == 0))
        elif observer == "BullyCoverageObserver":
            # cycles (after the warm-up cycle 0..1) where some alive node has no super-peer
            vals.append(sum(1 for r in rows[2:] if r[4] > 0))
    name = {"ConvergenceObserver": "cycles_to_full_convergence",
            "GossipObserver": "cycles_to_full_convergence",
            "BatteryObserver": "pct_nodes_alive_at_end",
            "BullyObserver": "cycles_without_superpeer",
            "BullyCoverageObserver": "cycles_with_orphans"}[observer]
    return name, vals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("configs", nargs="*")
    ap.add_argument("--all", action="store_true", help="every config/*.txt")
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--out", default="results/multiseed")
    a = ap.parse_args()

    configs = sorted((ROOT / "config").glob("*.txt")) if a.all else [ROOT / c for c in a.configs]
    if not configs:
        ap.error("give configs or --all")
    base = ROOT / a.out
    summary = []

    for cfg in configs:
        obs = observer_of(cfg)
        outdir = base / cfg.stem
        outdir.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(a.jobs) as ex:
            runs = list(ex.map(lambda s: run_one(cfg, s, outdir), range(1, a.seeds + 1)))

        cols = COLUMNS[obs]
        ncycles = min(len(r) for r in runs)
        with open(outdir / "per-cycle.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            head = ["cycle"]
            for c in cols[1:]:
                head += [f"{c}_{k}" for k in ("mean", "sd", "ci_low", "ci_high", "median", "q1", "q3")]
            w.writerow(head)
            for i in range(ncycles):
                row = [int(runs[0][i][0])]
                for j in range(1, len(cols)):
                    d = describe([r[i][j] for r in runs])
                    row += [round(d[k], 4) for k in ("mean", "sd", "ci_low", "ci_high", "median", "q1", "q3")]
                w.writerow(row)

        metric, vals = key_metric(obs, runs)
        clean = [v for v in vals if v == v]
        d = describe(clean) if clean else dict(n=0)
        summary.append(dict(config=cfg.stem, observer=obs, metric=metric,
                            failed_seeds=len(vals) - len(clean),
                            **{k: round(v, 3) if isinstance(v, float) else v for k, v in d.items()}))
        print(f"{cfg.stem:40s} {metric}: mean={d.get('mean', float('nan')):.3f} "
              f"CI95=[{d.get('ci_low', 0):.3f}, {d.get('ci_high', 0):.3f}] "
              f"median={d.get('median', 0):.3f} IQR=[{d.get('q1', 0):.3f}, {d.get('q3', 0):.3f}] "
              f"(n={d.get('n')})", flush=True)

    keys = ["config", "observer", "metric", "n", "failed_seeds", "mean", "sd",
            "ci_low", "ci_high", "median", "q1", "q3", "min", "max"]
    with open(base / "summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(summary)


if __name__ == "__main__":
    sys.exit(main())
