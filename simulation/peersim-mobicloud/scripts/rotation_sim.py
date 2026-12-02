#!/usr/bin/env python3
"""Step 6 (R2-3): distribution of super-peer duty under changing battery and link conditions.

One cluster of n phones, simulated for DAYS days with a STEP_S time step. The environment
(network sessions, charging schedule, reboots) is generated once per seed and replayed for
every policy; only the battery, which depends on who is super-peer, evolves per policy.

Phone model
  * Battery: drains BASE_i %/h (heterogeneous) plus SP_EXTRA %/h while super-peer; charges at
    CHARGE %/h when plugged (nightly window + random daytime top-ups). At 0 % the phone is off
    until it is plugged and back to 3 % (it then reboots).
  * Network: Wi-Fi / cellular / none, continuous-time Markov chain whose mean durations depend
    on the environment (stable, realistic, volatile). Online = battery > 0 and network != none.
  * Reboots: random, about one every 4 days; uptime restarts from 0.
  * Score = 0.4 battery + 0.4 min(1, uptime / 24 h) + 0.2 network (1.0 Wi-Fi, 0.7 cellular),
    refreshed every 30 s: the formula of ReliabilityScoreProviderImpl.kt.

Election (constants of the app)
  * Bully on the score among online candidates; an election lasts ELECTION_S.
  * A super-peer that goes offline is detected after SP_TIMEOUT_S (120 s).
  * Mandate of 30 min. Policies at mandate expiry:
      none     no rotation: the super-peer stays until it goes offline
      naive    abdicates and a new election is held at once; it is a candidate like the others
      cooldown abdicates even if alone, then 5 min hard cooldown (no candidacy at all)
      soft     current code (MandateRotationPolicy.kt): abdicates only if another member is
               online, then soft yield for 2 mandates: it does not answer ALIVE and delays its
               own candidacy by 20 s, so it wins only if no other candidate exists.

Usage: python rotation_sim.py <out.json> <env> <n> <sp_extra_pct_per_h> <seed>
"""
import json
import sys

import numpy as np

STEP_S = 5
DAYS = 3
MANDATE_S = 30 * 60
YIELD_S = 2 * MANDATE_S
YIELD_DELAY_S = 20
COOLDOWN_S = 5 * 60
SP_TIMEOUT_S = 120
ELECTION_S = 15            # 6 s monitoring window + 8 s ALIVE wait, rounded to the step
SCORE_EVERY_S = 30
CHARGE = 40.0              # % per hour when plugged
UPTIME_FULL_H = 24.0

ENVS = {  # mean durations (h) of Wi-Fi, cellular, offline sessions
    "stable":    (6.0, 1.0, 0.08),
    "realistic": (2.0, 1.5, 0.25),
    "volatile":  (0.7, 0.7, 0.33),
}
POLICIES = ["none", "naive", "cooldown", "soft"]
NET_SCORE = np.array([0.0, 0.7, 1.0])     # none, cellular, Wi-Fi


def make_env(env, n, seed):
    rng = np.random.default_rng(seed)
    T = int(DAYS * 86400 / STEP_S)
    dt_h = STEP_S / 3600
    mean = ENVS[env]
    # network: 2 = Wi-Fi, 1 = cellular, 0 = none
    net = np.zeros((T, n), dtype=np.int8)
    state = rng.choice([1, 2], size=n, p=[0.3, 0.7])
    dest = {2: ([1, 0], [0.7, 0.3]), 1: ([2, 0], [0.6, 0.4]), 0: ([2, 1], [0.5, 0.5])}
    leave = np.array([dt_h / mean[2], dt_h / mean[1], dt_h / mean[0]])
    for t in range(T):
        u = rng.random(n)
        for i in np.nonzero(u < leave[state])[0]:
            d, p = dest[int(state[i])]
            state[i] = rng.choice(d, p=p)
        net[t] = state
    # charging: nightly window + random daytime top-ups
    plug = np.zeros((T, n), dtype=bool)
    hours = (np.arange(T) * dt_h) % 24
    for i in range(n):
        start, dur = rng.uniform(21, 25), rng.uniform(6, 9)
        h = (hours - start) % 24
        plug[:, i] = h < dur
        t = 0
        while t < T:
            t += int(rng.exponential(8.0) / dt_h)
            if t < T:
                plug[t:t + int(rng.uniform(0.5, 2.0) / dt_h), i] = True
    reboot = rng.random((T, n)) < dt_h / (4 * 24)
    base = rng.uniform(2.0, 6.0, n)            # % per hour
    bat0 = rng.uniform(40, 100, n)
    up0 = rng.uniform(0, 48, n)                # hours since boot
    return dict(T=T, net=net, plug=plug, reboot=reboot, base=base, bat0=bat0, up0=up0)


def run(policy, E, n, sp_extra, seed):
    T, net, plug, reboot = E["T"], E["net"], E["plug"], E["reboot"]
    dt_h = STEP_S / 3600
    bat = E["bat0"].copy()
    up = E["up0"].copy()
    dead = np.zeros(n, dtype=bool)
    score = np.zeros(n)
    sp = -1
    mandate_end = 0
    yield_until = np.zeros(n)
    cool_until = np.zeros(n)
    elect_at = 0                     # time (s) at which the pending election completes, 0 = none
    sp_lost_at = None
    duty = np.zeros(n)               # seconds as super-peer
    duty_lowbat = 0.0
    sp_bat_sum = 0.0
    no_sp_with_online = 0
    online_time = 0
    elections = 0
    handovers = 0
    expiries = 0
    reelected = 0
    sp_deaths = 0
    distinct_per_day = [set() for _ in range(DAYS)]
    timeline = []
    last_holder = -1

    def start_election(now, extra=0):
        nonlocal elect_at
        if elect_at == 0:
            elect_at = now + ELECTION_S + extra

    for t in range(T):
        now = t * STEP_S
        # --- environment and battery
        r = reboot[t] & ~dead
        up[r] = 0.0
        up += dt_h
        drain = E["base"] * dt_h
        if sp >= 0:
            drain[sp] += sp_extra * dt_h
        bat = np.where(plug[t], np.minimum(100.0, bat + CHARGE * dt_h), bat - drain)
        died = (bat <= 0) & ~dead
        if died.any():
            bat[died] = 0.0
            dead |= died
            if sp >= 0 and died[sp]:
                sp_deaths += 1
        revive = dead & plug[t] & (bat >= 3.0)
        dead &= ~revive
        up[revive] = 0.0
        online = (~dead) & (net[t] > 0)
        if t % (SCORE_EVERY_S // STEP_S) == 0:
            score = 0.4 * bat / 100 + 0.4 * np.minimum(1.0, up / UPTIME_FULL_H) + 0.2 * NET_SCORE[net[t]]

        # --- super-peer failure detection
        if sp >= 0 and not online[sp]:
            if sp_lost_at is None:
                sp_lost_at = now
            if now - sp_lost_at >= SP_TIMEOUT_S:
                sp = -1
                sp_lost_at = None
                start_election(now)
        elif sp >= 0:
            sp_lost_at = None
        if sp < 0 and elect_at == 0 and online.any():
            start_election(now)

        # --- mandate expiry
        if sp >= 0 and online[sp] and now >= mandate_end and policy != "none":
            others = online.copy()
            others[sp] = False
            if policy == "soft" and not others.any():
                mandate_end = now + MANDATE_S          # renew: no successor
            else:
                expiries += 1
                old = sp
                if policy == "soft":
                    yield_until[old] = now + YIELD_S
                elif policy == "cooldown":
                    cool_until[old] = now + COOLDOWN_S
                sp = -1
                last_holder = old
                start_election(now)

        # --- election completion
        if elect_at and now >= elect_at:
            cand = online & (cool_until <= now)
            normal = cand & (yield_until <= now)
            if normal.any():
                idx = np.nonzero(normal)[0]
                winner = int(idx[np.argmax(score[idx])])
            elif cand.any():
                # only yielding nodes left: they stand after their extra delay
                if now < elect_at + YIELD_DELAY_S:
                    winner = -2
                else:
                    idx = np.nonzero(cand)[0]
                    winner = int(idx[np.argmax(score[idx])])
            else:
                winner = -1
            if winner == -2:
                pass                                  # wait for the yield delay to elapse
            elif winner >= 0:
                elections += 1
                if winner == last_holder:
                    reelected += 1
                if timeline and timeline[-1][1] != winner:
                    handovers += 1
                sp = winner
                mandate_end = now + MANDATE_S
                elect_at = 0
                timeline.append((now, winner))
                last_holder = -1
            else:
                elect_at = 0                          # nobody online: retry when someone is

        # --- accounting
        if online.any():
            online_time += STEP_S
            if sp < 0 or not online[sp]:
                no_sp_with_online += STEP_S
        if sp >= 0 and online[sp]:
            duty[sp] += STEP_S
            sp_bat_sum += bat[sp] * STEP_S
            if bat[sp] < 20:
                duty_lowbat += STEP_S
            distinct_per_day[min(DAYS - 1, int(now // 86400))].add(sp)

    total = duty.sum()
    share = duty / total if total else duty
    jain = float(total ** 2 / (n * (duty ** 2).sum())) if total else 0.0
    return dict(
        jain=jain, max_share=float(share.max()), share_sorted=sorted(share.tolist(), reverse=True),
        no_sp=no_sp_with_online / max(1, online_time),
        elections_per_h=elections / (DAYS * 24), handovers_per_h=handovers / (DAYS * 24),
        reelect_rate=reelected / expiries if expiries else 0.0, expiries=expiries,
        distinct_per_day=float(np.mean([len(s) for s in distinct_per_day])),
        sp_mean_battery=sp_bat_sum / total if total else 0.0,
        lowbat_share=duty_lowbat / total if total else 0.0,
        sp_deaths=sp_deaths,
        timeline=timeline[:2000],
    )


def main():
    out, env, n, sp_extra, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5])
    E = make_env(env, n, seed)
    res = {p: run(p, E, n, sp_extra, seed) for p in POLICIES}
    res["_cfg"] = dict(env=env, n=n, sp_extra=sp_extra, seed=seed,
                       online_frac=float(((E["net"] > 0)).mean()))
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh)


if __name__ == "__main__":
    main()
