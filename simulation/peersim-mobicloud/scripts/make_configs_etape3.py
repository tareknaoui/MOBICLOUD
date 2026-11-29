#!/usr/bin/env python3
"""Step 3 (R2-7): event-driven configs. Writes config/ed/*.txt.

Gossip: same scenario as step 2 (N = 1000, 500 blocks spread, WireKOut k = 5, fan-out 2,
60 periods of 2 s) but with per-node timers (period 2 s, jitter +/-20 %, random phase),
real messages with latency and losses.
Election: N = 1000, WireKOut k = 10, PING/PONG heartbeats, timeout 3 periods; all
super-peers are killed at t = 40 s (cycle 20) to measure re-election.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "config" / "ed"
OUT.mkdir(parents=True, exist_ok=True)

LAT = {"lat": (50, 300), "lathigh": (500, 1500)}


def transport(lat, loss):
    lo, hi = LAT[lat]
    return f"""protocol.urt peersim.transport.UniformRandomTransport
protocol.urt.mindelay {lo}
protocol.urt.maxdelay {hi}
protocol.tr peersim.transport.UnreliableTransport
protocol.tr.transport urt
protocol.tr.drop {loss / 100:.2f}
"""


def gossip(mode, loss, lat="lat", churn=0):
    name = f"ed-{mode}-1000-loss{loss}" + ("-lathigh" if lat == "lathigh" else "") + (f"-churn{churn}" if churn else "")
    lo, hi = LAT[lat]
    txt = f"""# Etape 3 -- validation evenementielle du gossip (R2-7)
# N=1000 mode={mode} fanout=2 periode=2000ms jitter=20% latence={lo}-{hi}ms pertes={loss}% churn={churn}%
random.seed 1234567890
network.size 1000
simulation.endtime 120000
simulation.logtime 1000000
protocol.linkable peersim.core.IdleProtocol
{transport(lat, loss)}protocol.dht mobicloud.MobiCloudGossipDhtED
protocol.dht.linkable linkable
protocol.dht.transport tr
protocol.dht.fanout 2
protocol.dht.mode {mode}
protocol.dht.fp 0.01
protocol.dht.aeEvery 10
protocol.dht.period 2000
protocol.dht.jitter 0.2
init.wire WireKOut
init.wire.k 5
init.wire.protocol linkable
init.seed mobicloud.InitialDhtSeeder
init.seed.protocol dht
init.seed.initialBlocks 500
init.seed.spread true
init.start mobicloud.EDStart
init.start.protocol dht
include.init wire seed start
"""
    if churn:
        txt += f"""control.churn mobicloud.ChurnControl
control.churn.churnRate {churn / 100:.2f}
control.churn.steady true
control.churn.step 10000
control.churn.from 10000
"""
    txt += """control.observer mobicloud.GossipObserver
control.observer.protocol dht
control.observer.targetSize 500
control.observer.timeUnit 2000
control.observer.step 2000
"""
    (OUT / f"{name}.txt").write_text(txt, encoding="utf-8")
    return name


def bully(loss, lat="lat", n=1000, k=10, end=80000):
    tag = "1000" if n == 1000 else f"cluster{n}"
    name = f"ed-bully-{tag}-loss{loss}" + ("-lathigh" if lat == "lathigh" else "")
    lo, hi = LAT[lat]
    txt = f"""# Etape 3 -- validation evenementielle de l'election (R2-7)
# N={n} k={k} PING/PONG periode=2000ms jitter=20% timeout=6000ms latence={lo}-{hi}ms pertes={loss}%
# tous les super-pairs sont tues a t = 40 s (cycle 20)
random.seed 1234567890
network.size {n}
simulation.endtime {end}
simulation.logtime 1000000
protocol.linkable peersim.core.IdleProtocol
{transport(lat, loss)}protocol.bully mobicloud.MobiCloudBullyElectionED
protocol.bully.linkable linkable
protocol.bully.transport tr
protocol.bully.period 2000
protocol.bully.jitter 0.2
protocol.bully.timeout 6000
init.wire WireKOut
init.wire.k {k}
init.wire.protocol linkable
init.start mobicloud.EDStart
init.start.protocol bully
include.init wire start
control.killer mobicloud.SuperPeerKillerControl
control.killer.protocol bully
control.killer.killAtCycle 40000
control.killer.all true
control.killer.step 2000
control.observer mobicloud.BullyCoverageObserver
control.observer.protocol bully
control.observer.linkable linkable
control.observer.timeUnit 2000
control.observer.step 2000
"""
    (OUT / f"{name}.txt").write_text(txt, encoding="utf-8")
    return name


def bully_cd(n=1000, k=10, cycles=40):
    name = "cd-bully-1000-killall" if n == 1000 else f"cd-bully-cluster{n}-killall"
    txt = f"""# Etape 3 -- reference en mode cycles pour l'election (meme scenario que ed-bully-*)
random.seed 1234567890
network.size {n}
simulation.cycles {cycles}
protocol.linkable peersim.core.IdleProtocol
protocol.bully mobicloud.MobiCloudBullyElection
protocol.bully.linkable linkable
init.wire WireKOut
init.wire.k {k}
init.wire.protocol linkable
include.init wire
control.killer mobicloud.SuperPeerKillerControl
control.killer.protocol bully
control.killer.killAtCycle 20
control.killer.all true
control.observer mobicloud.BullyCoverageObserver
control.observer.protocol bully
control.observer.linkable linkable
"""
    (OUT / f"{name}.txt").write_text(txt, encoding="utf-8")
    return name


if __name__ == "__main__":
    names = []
    for mode in ["full", "bloom-nosalt", "bloom-salt-ae"]:
        for loss in [0, 5, 10]:
            names.append(gossip(mode, loss))
    names.append(gossip("full", 5, "lathigh"))
    names.append(gossip("bloom-salt-ae", 5, "lathigh"))
    for mode in ["full", "bloom-salt-ae"]:
        for loss in [0, 5]:
            names.append(gossip(mode, loss, churn=20))
    for loss in [0, 5, 10]:
        names.append(bully(loss))
    names.append(bully(5, "lathigh"))
    names.append(bully_cd())
    # cluster complet (graphe complet de 50 noeuds) : un seul super-pair attendu
    for loss in [0, 5, 10, 20]:
        names.append(bully(loss, n=50, k=49, end=400000))
    names.append(bully(5, "lathigh", n=50, k=49, end=400000))
    names.append(bully_cd(n=50, k=49, cycles=200))
    print(len(names), "configs:", *names, sep="\n  ")
