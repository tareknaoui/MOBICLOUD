#!/usr/bin/env python3
"""Step 5 (R2-1): storage baselines under common assumptions (discrete-time Monte-Carlo).

Every scheme is replayed on the SAME node trace (same sessions, same permanent departures)
for a given seed, so that differences come from the scheme only.

Common node model
  * n nodes; node i has an intrinsic availability p_i (distribution: uniform, bimodal, beta)
    and alternates online / offline sessions (two-state Markov chain, mean online session
    S_ON hours, stationary probability p_i).
  * Permanent departures at rate `churn` per node and per day: the node's data is destroyed
    and its slot is taken by a fresh node (new p, new ring identifier), arriving online.
  * A fragment whose host has been unreachable for TAU hours is presumed lost and rebuilt
    elsewhere (same timeout for every scheme); rebuilding needs k fragments online.
    If the host comes back, its copy is reintegrated in a free slot or garbage-collected.
  * Each node stores at most CAP_MB; FILES = 2 n files of 4 MB, created after PRE_DAYS of
    history, then DAYS of measurement.
  * Traffic counts every repair (k fragments downloaded per rebuilt fragment) and every
    DHT migration.

Schemes
  rep3        replication x3, random placement, index replicated by gossip (0-hop lookup)
  past        PAST-like: replication x3 on the successors of the key (Chord ring)
  dhash       DHash-like: erasure coding 7-of-14 on the successors of the key
  rs42        Reed-Solomon (4,2) fixed, random placement, gossip index
  mobi_*      MobiCloud: RS(4, m), m = smallest value with Poisson-binomial availability
              >= 0.999 over the k + m best-scored hosts, m <= 2k (ParityPolicy.kt), placement
              on the best scores (SelectOptimalPeersUseCase.kt), gossip index. Score models:
                oracle   score = true p_i (upper bound)
                noisy    p_i + N(0, 0.1) clipped to [0, 1] (a proxy score that saturates at 1,
                         as the app's battery/uptime/network score does)
                hist     observed online fraction over a sliding 7-day window, Laplace prior

Usage: python baselines_sim.py <out.json> <dist> <churn_per_day> <n> <seed>
"""
import json
import math
import sys

import numpy as np

STEP_H = 0.25            # 15 min
PRE_DAYS = 7             # history before files are created (for the observed score)
DAYS = 30                # measurement
S_ON = 4.0               # mean online session (h)
TAU = 12.0               # timeout before a missing fragment is rebuilt (h)
FILE_MB = 4.0
CAP_MB = 50.0
TARGET = 0.999
K_MOBI = 4
SIGMA = 0.1

BASE = {
    "rep3":  dict(n=3, k=1, place="random", lookup="index"),
    "past":  dict(n=3, k=1, place="dht", lookup="dht"),
    "dhash": dict(n=14, k=7, place="dht", lookup="dht"),
    "rs42":  dict(n=6, k=4, place="random", lookup="index"),
    "mobi_oracle": dict(n=None, k=K_MOBI, place="score", lookup="index", score="oracle"),
    "mobi_noisy":  dict(n=None, k=K_MOBI, place="score", lookup="index", score="noisy"),
    "mobi_hist":   dict(n=None, k=K_MOBI, place="score", lookup="index", score="hist"),
    # Correctif applique a l'application (PeerAvailabilityEstimator + SelectOptimalPeersUseCase) :
    # disponibilite observee bornee a 0.99, marge de churn 0.025, placement pondere
    # (Efraimidis-Spirakis) avec repli sur les mieux classes si le tirage manque la cible.
    "mobi_fix":    dict(n=None, k=K_MOBI, place="wspread", lookup="index", score="histfix"),
}
FIX_CAP = 0.99
FIX_MARGIN = 0.025


def draw_p(dist, rng, size):
    if dist == "uniform":
        p = rng.uniform(0.3, 0.99, size)
    elif dist == "bimodal":
        good = rng.random(size) < 0.7
        p = np.where(good, rng.uniform(0.85, 0.99, size), rng.uniform(0.2, 0.5, size))
    elif dist == "beta":
        p = rng.beta(5, 2, size)
    else:
        raise ValueError(dist)
    return np.clip(p, 0.05, 0.99)


def make_trace(dist, churn, n, seed):
    rng = np.random.default_rng(seed)
    T = int((PRE_DAYS + DAYS) * 24 / STEP_H)
    p = draw_p(dist, rng, n)
    noise = rng.normal(0, SIGMA, n)
    ring = rng.random(n)
    online = np.zeros((T, n), dtype=bool)
    ptrue = np.zeros((T, n))
    noisy = np.zeros((T, n))
    state = rng.random(n) < p
    depart = []
    q_dep = churn * STEP_H / 24.0
    a = STEP_H / S_ON
    t0 = int(PRE_DAYS * 24 / STEP_H)
    for t in range(T):
        b = np.minimum(1.0, a * p / (1 - p))
        u = rng.random(n)
        state = np.where(state, u >= a, u < b)
        if t >= t0:                                        # departures during measurement only
            for i in np.nonzero(rng.random(n) < q_dep)[0]:
                p[i] = draw_p(dist, rng, 1)[0]
                noise[i] = rng.normal(0, SIGMA)
                depart.append((t, int(i), float(rng.random())))
                state[i] = True
        online[t] = state
        ptrue[t] = p
        noisy[t] = np.clip(p + noise, 0, 1)
    # observed score: fraction of time seen online over a sliding 7-day window, with a
    # Laplace prior (on + 1) / (seen + 2) so that newcomers start at 0.5 and never reach 1
    W = int(7 * 24 / STEP_H)
    hist = np.zeros((T, n))
    on_cnt = np.zeros(n)
    seen = np.zeros(n)
    arrival = np.zeros(n, dtype=int)
    dep_by_t = {}
    for ev in depart:
        dep_by_t.setdefault(ev[0], []).append(ev[1])
    for t in range(T):
        for i in dep_by_t.get(t, []):
            on_cnt[i] = 0; seen[i] = 0; arrival[i] = t
        on_cnt += online[t]
        seen += 1
        if t >= W:
            old = (t - W) >= arrival
            on_cnt -= online[t - W] & old
            seen -= old
        hist[t] = (on_cnt + 1) / (seen + 2)
    return dict(online=online, depart=depart, ring0=ring, T=T, t0=t0,
                scores=dict(oracle=ptrue, noisy=noisy, hist=hist,
                            histfix=np.minimum(hist, FIX_CAP) * (1 - FIX_MARGIN)))


def pb_tail(ps, k):
    dist = np.zeros(k + 1)
    dist[0] = 1.0
    for p in ps:
        dist[k] += dist[k - 1] * p
        for j in range(k - 1, 0, -1):
            dist[j] = dist[j] * (1 - p) + dist[j - 1] * p
        dist[0] *= (1 - p)
    return dist[k]


def minimal_parity(ranked, k, target=TARGET):
    upper = min(2 * k, len(ranked) - k)
    best = 1
    for m in range(1, upper + 1):
        best = m
        if pb_tail(ranked[:k + m], k) >= target:
            break
    return best


def run_scheme(name, tr, n_nodes, seed):
    sc = BASE[name]
    rng = np.random.default_rng(seed * 1000 + list(BASE).index(name))
    T, t0, online = tr["T"], tr["t0"], tr["online"]
    S = tr["scores"].get(sc.get("score", "oracle"))
    ring = tr["ring0"].copy()
    files = 2 * n_nodes
    keys = rng.random(files)
    k = sc["k"]
    frag_mb = FILE_MB / k
    used = np.zeros(n_nodes)
    tx = np.zeros(n_nodes)
    rx = np.zeros(n_nodes)

    def eligible(t, exclude):
        ok = online[t] & (used + frag_mb <= CAP_MB)
        if exclude:
            ok[list(exclude)] = False
        return np.nonzero(ok)[0]

    def choose(t, f, exclude):
        cand = eligible(t, exclude)
        if len(cand) == 0:
            return -1
        if sc["place"] == "random":
            return int(rng.choice(cand))
        if sc["place"] == "score":
            return int(cand[np.argmax(S[t][cand])])
        if sc["place"] == "wspread":
            w = S[t][cand]
            return int(rng.choice(cand, p=w / w.sum()))
        return int(cand[np.argmin((ring[cand] - keys[f]) % 1.0)])

    width = 3 * K_MOBI if sc["n"] is None else sc["n"]
    nfr = np.zeros(files, dtype=int)
    holder = np.full((files, width), -1, dtype=int)
    for f in range(files):
        if sc["place"] == "wspread":
            cand = eligible(t0, None)
            w = S[t0][cand]
            spread = cand[np.argsort(-(np.log(1.0 - rng.random(len(cand))) / w))]
            best = cand[np.argsort(-w)]
            m_s = minimal_parity(S[t0][spread], k)
            a_s = pb_tail(S[t0][spread][:k + m_s], k)
            m_b = minimal_parity(S[t0][best], k)
            a_b = pb_tail(S[t0][best][:k + m_b], k)
            order, m = (spread, m_s) if (a_s >= TARGET or (a_b < TARGET and a_s >= a_b)) else (best, m_b)
            nfr[f] = k + m
            s = 0
            for h in order:
                if s == nfr[f]:
                    break
                if used[h] + frag_mb <= CAP_MB:
                    holder[f, s] = h
                    used[h] += frag_mb
                    s += 1
            continue
        if sc["n"] is None:
            cand = eligible(t0, None)
            ranked = cand[np.argsort(-S[t0][cand])]
            nfr[f] = k + minimal_parity(S[t0][ranked], k)
        else:
            nfr[f] = sc["n"]
        for s in range(nfr[f]):
            h = choose(t0, f, set(holder[f][holder[f] >= 0]))
            if h >= 0:
                holder[f, s] = h
                used[h] += frag_mb
    slot_ok = np.arange(width)[None, :] < nfr[:, None]
    down_since = np.full((files, width), -1, dtype=int)
    lost = np.zeros(files, dtype=bool)
    orph = {}                                   # f -> nodes still holding a superseded copy
    GHOST = -2
    dep_by_t = {}
    for ev in tr["depart"]:
        dep_by_t.setdefault(ev[0], []).append(ev)
    tau_steps = int(TAU / STEP_H)
    unavail = samples = 0
    unavail_files = np.zeros(files, dtype=bool)
    repair_mb = migr_mb = 0.0
    repairs = 0
    load = []
    episodes = 0
    prev_avail = np.ones(files, dtype=bool)

    for t in range(t0, T):
        on_t = online[t]
        for (_, i, nr) in dep_by_t.get(t, []):
            holder[holder == i] = GHOST
            for f in list(orph):
                if i in orph[f]:
                    orph[f].remove(i)
                    if not orph[f]:
                        del orph[f]
            used[i] = 0.0
            ring[i] = nr
            if sc["place"] == "dht":
                # DHT invariant: the newcomer takes over the keys it now succeeds
                for f in range(files):
                    if lost[f]:
                        continue
                    hs = [(s, holder[f, s]) for s in range(nfr[f]) if holder[f, s] >= 0]
                    if not hs or used[i] + frag_mb > CAP_MB:
                        continue
                    s_far, h_far = max(hs, key=lambda x: (ring[x[1]] - keys[f]) % 1.0)
                    if (nr - keys[f]) % 1.0 < (ring[h_far] - keys[f]) % 1.0:
                        holder[f, s_far] = i
                        used[h_far] -= frag_mb
                        used[i] += frag_mb
                        down_since[f, s_far] = -1
                        if on_t[h_far]:
                            tx[h_far] += frag_mb; rx[i] += frag_mb; migr_mb += frag_mb
                        else:
                            srcs = [h for (_, h) in hs if h != h_far and on_t[h]][:k]
                            for h in srcs:
                                tx[h] += frag_mb
                            rx[i] += k * frag_mb; migr_mb += k * frag_mb

        # returning hosts: reintegrate a superseded copy into a free slot, else delete it
        for f in list(orph):
            keep = []
            for h in orph[f]:
                if not on_t[h]:
                    keep.append(h)
                    continue
                empty = [s for s in range(nfr[f]) if holder[f, s] == -1]
                if empty and h not in holder[f]:
                    holder[f, empty[0]] = h
                    down_since[f, empty[0]] = -1
                else:
                    used[h] -= frag_mb
            if keep:
                orph[f] = keep
            else:
                del orph[f]

        on = np.zeros_like(holder, dtype=bool)
        real = holder >= 0
        on[real] = on_t[holder[real]]
        cnt = on.sum(axis=1)
        for f, hs in orph.items():
            cnt[f] += sum(1 for h in hs if on_t[h])
        avail = (cnt >= k) & ~lost

        miss = slot_ok & (holder != -1) & ~on
        down_since[miss & (down_since < 0)] = t
        down_since[on] = -1
        expired = miss & (down_since >= 0) & (t - down_since >= tau_steps)
        for f, s in zip(*np.nonzero(expired)):
            h = holder[f, s]
            if h >= 0:
                orph.setdefault(f, []).append(h)
            holder[f, s] = -1
            down_since[f, s] = -1

        alive_frag = (holder >= 0).sum(axis=1)
        for f, hs in orph.items():
            alive_frag[f] += len(hs)
        lost |= alive_frag < k

        need = slot_ok & (holder == -1)
        for f in np.nonzero(need.any(axis=1) & avail)[0]:
            srcs = [holder[f, s] for s in range(nfr[f]) if holder[f, s] >= 0 and on_t[holder[f, s]]]
            srcs += [h for h in orph.get(f, []) if on_t[h]]
            srcs = srcs[:k]
            for s in np.nonzero(need[f])[0]:
                h = choose(t, f, set(holder[f][holder[f] >= 0]) | set(orph.get(f, [])))
                if h < 0:
                    break
                holder[f, s] = h
                used[h] += frag_mb
                for src in srcs:
                    tx[src] += frag_mb
                rx[h] += k * frag_mb
                repair_mb += k * frag_mb
                repairs += 1

        unavail += int((~avail).sum())
        samples += files
        unavail_files |= ~avail
        episodes += int((prev_avail & ~avail).sum())
        prev_avail = avail
        if (t - t0) % 96 == 0:
            load.append(used.copy())

    L = np.mean(load, axis=0)
    Ls = np.sort(L)[::-1]
    return dict(
        unavail=unavail / samples,
        files_hit=float(unavail_files.mean()),
        episodes_per_file=episodes / files,
        lost_pct=100.0 * lost.mean(),
        overhead=float(nfr.mean() / k),
        repair_mb_day=repair_mb / DAYS / n_nodes,
        migr_mb_day=migr_mb / DAYS / n_nodes,
        traffic_mb_day=(repair_mb + migr_mb) / DAYS / n_nodes,
        tx_max_day=float(tx.max() / DAYS), rx_max_day=float(rx.max() / DAYS),
        tx_mean_day=float(tx.mean() / DAYS), rx_mean_day=float(rx.mean() / DAYS),
        repairs_per_file=repairs / files,
        load_top10=float(Ls[: max(1, n_nodes // 10)].sum() / max(1e-9, Ls.sum())),
        load_max_mb=float(Ls[0]), load_mean_mb=float(L.mean()),
        lookup_hops=0.5 * math.log2(n_nodes) if sc["lookup"] == "dht" else 0.0,
    )


def main():
    out, dist, churn, n, seed = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
    tr = make_trace(dist, churn, n, seed)
    res = {name: run_scheme(name, tr, n, seed) for name in BASE}
    res["_cfg"] = dict(dist=dist, churn=churn, n=n, seed=seed,
                       mean_online=float(tr["online"][tr["t0"]:].mean()),
                       departures=len(tr["depart"]))
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh)


if __name__ == "__main__":
    main()
