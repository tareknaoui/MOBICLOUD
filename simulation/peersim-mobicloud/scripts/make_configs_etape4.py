#!/usr/bin/env python3
"""Step 4 (R2-8): energy-cost sensitivity. Writes config/energy/*.txt.

Same scenario as the step-1 battery runs (N = 1000, WireKOut k = 5, 100 blocks,
cycle-driven), for fan-out 2, 3 and 5, with:
  A. grid   : costPerSend x costPerReceive in {0.1, 0.2, 0.5, 1, 2} % per message (25 pairs,
              TX/RX ratio from 0.05 to 20)
  B. ratio  : fixed total cost 0.8 % per exchange, TX/RX ratio 0.1 ... 10
  C. idle   : postulated costs (0.5 / 0.3) plus a fixed cost per cycle (standby, OS)
The run stops once fewer than 40 % of the nodes are alive (half-life reached).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "config" / "energy"
OUT.mkdir(parents=True, exist_ok=True)

FANOUTS = [2, 3, 5]
GRID = [0.1, 0.2, 0.5, 1.0, 2.0]
RATIOS = [0.1, 0.25, 0.5, 1.0, 5 / 3, 2.5, 4.0, 10.0]
IDLE = [0.4, 0.8, 1.6, 4.0]


def fmt(x):
    return f"{x:.4f}".rstrip("0").rstrip(".")


def cfg(name, f, s, r, idle=0.0):
    # generous horizon: the half-life is about 100 / (f (s + r) + idle) cycles, x 2 for isolated survivors
    cycles = int(min(3000, 2.5 * 100 / (2 * (s + r) + idle))) + 40
    txt = f"""# Etape 4 -- sensibilite energetique (R2-8)
# fanout={f} costPerSend={fmt(s)} costPerReceive={fmt(r)} costPerCycle={fmt(idle)} (% de batterie)
random.seed 1234567890
network.size 1000
simulation.cycles {cycles}
protocol.linkable peersim.core.IdleProtocol
protocol.battery mobicloud.BatteryProtocol
protocol.battery.initialLevel 100.0
protocol.battery.costPerSend {fmt(s)}
protocol.battery.costPerReceive {fmt(r)}
protocol.battery.costPerCycle {fmt(idle)}
protocol.dht mobicloud.MobiCloudGossipDht
protocol.dht.linkable linkable
protocol.dht.fanout {f}
protocol.dht.battery battery
init.wire WireKOut
init.wire.k 5
init.wire.protocol linkable
init.seed mobicloud.InitialDhtSeeder
init.seed.protocol dht
init.seed.initialBlocks 100
include.init wire seed
control.observer mobicloud.BatteryObserver
control.observer.battery battery
control.observer.stopBelow 0.4
"""
    (OUT / f"{name}.txt").write_text(txt, encoding="utf-8")
    return name


if __name__ == "__main__":
    names = []
    for f in FANOUTS:
        for s in GRID:
            for r in GRID:
                names.append(cfg(f"grid-s{fmt(s)}-r{fmt(r)}-f{f}", f, s, r))
        for q in RATIOS:
            s = 0.8 * q / (1 + q)
            names.append(cfg(f"ratio-{fmt(q)}-f{f}", f, s, 0.8 - s))
        for b in IDLE:
            names.append(cfg(f"idle-{fmt(b)}-f{f}", f, 0.5, 0.3, b))
    print(len(names), "configs")
