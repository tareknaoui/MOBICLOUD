#!/usr/bin/env python3
"""Analyse du gossip sur le banc (sortie de collect-events.ps1), réponse à R2-6 / R2-4.

Trafic (lignes GOSSIP_TRAFFIC, une par minute et par téléphone) :
  - octets émis par nœud et par seconde : médiane et IQR sur les fenêtres ;
  - octets émis par tour initié (filtre de Bloom + requête + réponse, tous nœuds confondus) ;
  - répartition Bloom / requête / réponse, part des tours « en phase » (aucun delta),
    nombre de tours d'anti-entropie.
Convergence (DHT_ENTRY_CREATED à l'origine, DHT_ENTRY_LEARNED ailleurs) :
  - pour chaque entrée créée dans la fenêtre : délai jusqu'à ce que tous les téléphones
    la connaissent ; médiane, IQR, p95, maximum ; entrées incomplètes.
Les horloges des téléphones sont ramenées à celle du PC (précision ~1 s, comme
analyze-faults.py). Octets = messages protobuf sérialisés, sans trame du relais ni TLS.

    python scripts/experiments/analyze-gossip.py measurements/gossip/20261206-140000 [--csv out.csv]
"""
import csv
import glob
import os
import re
import statistics
import sys


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def fields(detail):
    out = {}
    for part in (detail or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k] = v
    return out


def quartiles(xs):
    xs = sorted(xs)
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0], xs[0], xs[0]
    q = statistics.quantiles(xs, n=4, method="inclusive")
    return q[0], statistics.median(xs), q[2]


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    i = min(len(xs) - 1, max(0, round(p / 100 * (len(xs) - 1))))
    return xs[i]


def load(run_dir):
    offsets = {}
    p = os.path.join(run_dir, "offsets.csv")
    if os.path.exists(p):
        offsets = {re.sub(r"[^A-Za-z0-9]", "_", r["serial"]): int(r["offset_ms"]) for r in read_csv(p)}
    window = None
    p = os.path.join(run_dir, "window.csv")
    if os.path.exists(p):
        r = read_csv(p)[0]
        window = (int(r["start_ms"]), int(r["end_ms"]))

    phones = {}
    for path in sorted(glob.glob(os.path.join(run_dir, "events_*.csv"))):
        name = os.path.basename(path)[len("events_"):-len(".csv")]
        phone = name.split("__")[0]           # events_X__1.csv : fichier tourné du même téléphone
        off = offsets.get(phone, 0)
        rows = phones.setdefault(phone, [])
        for r in read_csv(path):
            try:
                t = int(r["timestamp_ms"]) - off
            except (KeyError, ValueError):
                continue
            rows.append((t, r["type"], float(r.get("value") or 0), fields(r.get("detail"))))
    for rows in phones.values():
        rows.sort(key=lambda x: x[0])
    return phones, window, bool(offsets)


def in_window(t, window, slack_ms=0):
    return window is None or (window[0] - slack_ms <= t <= window[1] + slack_ms)


def traffic(phones, window):
    kinds = ["bloom", "req", "resp"]
    rate_tx = []          # octets émis / s, une valeur par fenêtre et par nœud
    tot = {f"{d}_{k}_b": 0 for d in ("tx", "rx") for k in kinds}
    rounds = in_sync = rx_bloom = anti = 0
    per_phone = {}
    for phone, rows in phones.items():
        n = 0
        for t, typ, _, f in rows:
            if typ != "GOSSIP_TRAFFIC" or not in_window(t, window):
                continue
            n += 1
            w_ms = int(f.get("window_ms", 0)) or 60_000
            tx = sum(int(f.get(f"tx_{k}_b", 0)) for k in kinds)
            rate_tx.append(tx * 1000.0 / w_ms)
            for key in tot:
                tot[key] += int(f.get(key, 0))
            rounds += int(f.get("rounds", 0))
            in_sync += int(f.get("in_sync", 0))
            rx_bloom += int(f.get("rx_bloom_n", 0))
            anti += int(f.get("anti_entropy", 0))
        per_phone[phone] = n
    tx_total = sum(tot[f"tx_{k}_b"] for k in kinds)
    return {
        "windows": sum(per_phone.values()),
        "windows_per_phone": per_phone,
        "tx_rate_q": quartiles(rate_tx),
        "rounds": rounds,
        "tx_bytes_per_round": (tx_total / rounds) if rounds else None,
        "share": {k: (tot[f"tx_{k}_b"] / tx_total if tx_total else 0.0) for k in kinds},
        "in_sync_fraction": (in_sync / rx_bloom) if rx_bloom else None,
        "anti_entropy_rounds": anti,
    }


def convergence(phones, window):
    n_phones = len(phones)
    created, learned = {}, {}
    for phone, rows in phones.items():
        for t, typ, _, f in rows:
            block = f.get("block")
            if not block:
                continue
            if typ == "DHT_ENTRY_CREATED":
                created.setdefault(block, []).append((t, phone))
            elif typ == "DHT_ENTRY_LEARNED":
                learned.setdefault(block, {}).setdefault(phone, t)
    delays, incomplete, rows_out = [], 0, []
    for block, origins in created.items():
        t0 = min(t for t, _ in origins)
        if not in_window(t0, window):
            continue
        knowers = {p for _, p in origins}
        times = dict(learned.get(block, {}))
        for p in knowers:
            times.pop(p, None)
        reached = knowers | set(times)
        complete = len(reached) >= n_phones
        last = max(times.values()) if times else t0
        d = max(0, last - t0)
        rows_out.append({"block": block, "created_ms": t0, "phones": len(reached),
                         "complete": int(complete), "delay_ms": d if complete else ""})
        if complete:
            delays.append(d)
        else:
            incomplete += 1
    return {"entries": len(rows_out), "complete": len(delays), "incomplete": incomplete,
            "q": quartiles(delays), "p95": pct(delays, 95), "max": max(delays) if delays else None,
            "rows": rows_out, "phones": n_phones}


def fmt(x, unit="", nd=0):
    return "-" if x is None else f"{x:.{nd}f}{unit}"


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    run_dir = argv[1]
    phones, window, has_offsets = load(run_dir)
    if not phones:
        print(f"Aucun events_*.csv dans {run_dir}")
        return 1
    tr = traffic(phones, window)
    cv = convergence(phones, window)

    print(f"Téléphones : {len(phones)}  |  fenêtre : "
          f"{'tout le journal' if window is None else f'{(window[1] - window[0]) / 60000:.1f} min'}"
          f"{'' if has_offsets else '  (sans offsets.csv : horloges non corrigées)'}")
    print("\n== Trafic gossip ==")
    print(f"fenêtres d'une minute : {tr['windows']}  {tr['windows_per_phone']}")
    q = tr["tx_rate_q"]
    if q:
        print(f"octets émis par nœud : médiane {q[1]:.0f} B/s  (IQR {q[0]:.0f}–{q[2]:.0f})")
    print(f"tours initiés : {tr['rounds']}  |  octets émis par tour : {fmt(tr['tx_bytes_per_round'], ' B')}")
    print("répartition des octets émis : " + ", ".join(f"{k} {v * 100:.0f} %" for k, v in tr["share"].items()))
    print(f"Bloom reçus déjà en phase (aucun delta) : {fmt(None if tr['in_sync_fraction'] is None else tr['in_sync_fraction'] * 100, ' %')}"
          f"  |  tours d'anti-entropie : {tr['anti_entropy_rounds']}")

    print("\n== Convergence ==")
    print(f"entrées créées dans la fenêtre : {cv['entries']}  |  connues de tous les {cv['phones']} téléphones : "
          f"{cv['complete']}  |  incomplètes : {cv['incomplete']}")
    if cv["q"]:
        q = cv["q"]
        print(f"délai jusqu'au dernier téléphone : médiane {q[1] / 1000:.1f} s  (IQR {q[0] / 1000:.1f}–{q[2] / 1000:.1f}),"
              f"  p95 {cv['p95'] / 1000:.1f} s,  max {cv['max'] / 1000:.1f} s")
    print("(précision des délais ~1 s : horloges ramenées au PC à la seconde près)")

    if "--csv" in argv:
        out = argv[argv.index("--csv") + 1]
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["block", "created_ms", "phones", "complete", "delay_ms"])
            w.writeheader()
            w.writerows(cv["rows"])
        print(f"détail par entrée : {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
