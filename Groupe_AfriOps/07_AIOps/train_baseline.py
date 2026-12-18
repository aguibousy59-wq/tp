"""Construit une REFERENCE STATISTIQUE du laboratoire sain a partir de mesures reelles.

Pourquoi pas un modele ML : avec quelques dizaines de releves, Isolation Forest ne distinguait pas une
panne de latence a CPU typique d'un etat sain (scores -0,006 contre -0,006), et son seuil par defaut
classait des etats sains en anomalie. Une reference robuste (mediane et ecart robuste par metrique) est
adaptee a peu de donnees et dit QUELLE metrique devie et de combien. Elle reste INDICATIVE : aucun effet
sur l'etat decide par les regles, et pas de fichier pickle a charger.

Limite connue : l'erreur vaut 0 sur toute la base saine, elle n'a aucune variance a apprendre ; les
pannes "erreurs seules" restent detectees par les REGLES, pas par cette reference.

Utilisation (laboratoire lance, du trafic sain en continu pendant la collecte) :
  python train_baseline.py --samples 40 --interval 5
"""
import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone

import decision
import prometheus_collect as pc

FEATURES = ["cpu", "latency_ms", "error"]
SCORED = ("cpu", "latency_ms")                       # metriques comparees a la reference
MIN_SIGMA = {"cpu": 0.5, "latency_ms": 10.0}         # plancher : evite un ecart nul sur une base tres calme
K_MIN = 5.0                                          # nombre minimal d'ecarts robustes avant de signaler
K_MARGIN = 1.25                                      # marge sur le pire releve sain d'entrainement


def healthy(m):
    """Un releve n'est utilisable comme reference que s'il est complet ET sain."""
    return bool(
        m.get("error_msg") is None and m.get("up") == 1 and m.get("traffic")
        and all(m.get(k) is not None for k in FEATURES)
        and decision.decide(m["cpu"], m["latency_ms"], m["error"])[0] == "NORMAL"
    )


def gather(n, interval, base=None, collector=pc.collect, sleep=time.sleep):
    rows, rejected = [], 0
    for i in range(n):
        m = collector(base)
        if healthy(m):
            rows.append([m[k] for k in FEATURES])
        else:
            rejected += 1
        if i < n - 1:
            sleep(interval)
    return rows, rejected


def robust_stats(values, min_sigma):
    med = statistics.median(values)
    mad = statistics.median(abs(v - med) for v in values)
    sigma = max(1.4826 * mad, 0.1 * abs(med), min_sigma)
    return {"median": round(med, 4), "sigma": round(sigma, 4), "min": round(min(values), 4), "max": round(max(values), 4)}


def zscores(stats, point):
    """Ecart robuste de chaque metrique a la reference : (valeur - mediane) / sigma."""
    return {f: (point[i] - stats[f]["median"]) / stats[f]["sigma"]
            for i, f in enumerate(FEATURES) if f in SCORED}


def fit(rows, k_min=K_MIN):
    stats = {f: robust_stats([r[i] for r in rows], MIN_SIGMA[f]) for i, f in enumerate(FEATURES) if f in SCORED}
    worst = max(abs(z) for r in rows for z in zscores(stats, r).values())
    return {"stats": stats, "k": round(max(k_min, K_MARGIN * worst), 2), "worst_train_z": round(worst, 2)}


def is_anomalous(base, point):
    z = zscores(base["stats"], point)
    worst = max(z, key=lambda f: abs(z[f]))
    return abs(z[worst]) > base["k"], z, worst


def train(rows, seed=42):
    """Construit la reference sur 80 % des releves, mesure les fausses alertes sur les 20 % restants."""
    import random
    rows = [list(r) for r in rows]
    random.Random(seed).shuffle(rows)
    cut = max(1, int(len(rows) * .8))
    train_rows, hold = rows[:cut], rows[cut:]
    base = fit(train_rows)
    fp = sum(is_anomalous(base, r)[0] for r in hold)
    hi = max(r[1] for r in rows)
    cpu_med = base["stats"]["cpu"]["median"]
    # Pannes evidentes a CPU TYPIQUE (cas realiste) et surcharge : la reference doit toutes les voir.
    stress = [[cpu_med, 4000.0, 1.0], [cpu_med, hi * 10, 0.0], [95.0, 2500.0, .30]]
    caught = sum(is_anomalous(base, s)[0] for s in stress)
    report = {"fit": len(train_rows), "holdout": len(hold), "holdout_false_positives": fp,
              "stress_points": len(stress), "stress_detected": caught,
              "k": base["k"], "worst_train_z": base["worst_train_z"]}
    final = fit(rows)       # reference definitive : tous les releves sains
    return final, report


def save(base, report, path, rejected):
    info = {"created": datetime.now(timezone.utc).isoformat(), "kind": "robust-median-mad",
            "features": list(SCORED), "samples": report["fit"] + report["holdout"],
            "rejected_samples": rejected, "k": base["k"], "stats": base["stats"], "report": report,
            "note": "Reference indicative, calibree sur UNE seule session de mesures du laboratoire sain."}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
    return info


def main(argv=None, collector=pc.collect, sleep=time.sleep):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--samples", type=int, default=40)
    p.add_argument("--interval", type=float, default=5)
    p.add_argument("--min-samples", type=int, default=20, help="en dessous, on refuse de construire la reference")
    p.add_argument("--prom", default=None)
    p.add_argument("--out", default="baseline_lab.json")
    a = p.parse_args(argv)
    rows, rejected = gather(a.samples, a.interval, a.prom, collector, sleep)
    print(f"releves utilisables : {len(rows)} / {a.samples} (rejetes : {rejected})")
    if len(rows) < a.min_samples:
        print(f"Refuse : au moins {a.min_samples} releves sains sont necessaires "
              "(laboratoire lance ? trafic present ? tout est-il sain ?)")
        return 2
    base, report = train(rows)
    info = save(base, report, a.out, rejected)
    print(json.dumps({"report": info["report"], "stats": info["stats"]}, ensure_ascii=False))
    print(f"reference : {a.out}")
    if report["stress_detected"] < report["stress_points"]:
        print("ATTENTION : la reference ne voit pas toutes les pannes evidentes de controle.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
