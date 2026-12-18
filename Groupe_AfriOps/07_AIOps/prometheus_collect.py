"""Collecte des metriques depuis l'API Prometheus (bibliotheque standard uniquement).

Regle de base : une serie absente ou non finie donne None, jamais zero. L'adresse se regle avec
PROM_URL : http://prometheus:9090 dans le reseau Docker (defaut), http://localhost:9090 depuis l'hote.
"""
import json
import math
import os
import statistics
import time
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import urlopen

BASE = os.environ.get("PROM_URL", "http://prometheus:9090")

# Fenetre courte (1 min) : une fenetre de 5 min restait "sale" apres un incident et classait
# un etat sain en CRITICAL (constat de l'etape 6).
CPU = '100*rate(process_cpu_seconds_total{job="payment"}[1m])'
P95_MS = '1000*histogram_quantile(0.95,sum by (le)(rate(afriops_latency_seconds_bucket[1m])))'
ERR = ('(sum(rate(afriops_requests_total{status="error"}[1m])) or vector(0))'
       ' / (sum(rate(afriops_requests_total[1m])) > 0)')
TRAFFIC = 'sum(rate(afriops_requests_total{service="payment"}[1m]))'
UP = 'up{job="payment"}'


def fast_base(base):
    """Sous Windows, 'localhost' tente IPv6 d'abord : ~2 s perdues PAR requete (mesure : 10,5 s contre
    0,3 s par releve complet). On utilise donc 127.0.0.1, qui est aussi ce que Docker publie ici."""
    parts = urlsplit(base)
    if parts.hostname == "localhost":
        netloc = "127.0.0.1" + (f":{parts.port}" if parts.port else "")
        return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    return base


def query(expr, base=None, timeout=5):
    """Valeur unique d'une requete instantanee, ou None si absente / multiple / non finie."""
    url = fast_base(base or BASE) + "/api/v1/query?" + urlencode({"query": expr})
    with urlopen(url, timeout=timeout) as r:
        data = json.load(r)
    if data.get("status") != "success":
        raise RuntimeError(data)
    rows = data["data"]["result"]
    if len(rows) != 1:
        return None
    value = float(rows[0]["value"][1])
    return value if math.isfinite(value) else None


def collect(base=None):
    """Un releve complet. En cas d'erreur reseau, toutes les valeurs sont None et 'error' est renseigne."""
    out = {"up": None, "cpu": None, "latency_ms": None, "error": None, "traffic": None, "error_msg": None}
    try:
        out["up"] = query(UP, base)
        out["cpu"] = query(CPU, base)
        out["latency_ms"] = query(P95_MS, base)
        out["error"] = query(ERR, base)
        out["traffic"] = query(TRAFFIC, base)
    except Exception as e:  # reseau, JSON, statut : on ne devine rien
        out = dict.fromkeys(out, None)
        out["error_msg"] = type(e).__name__
    return out


def aggregate(samples):
    """Mediane par metrique sur plusieurs releves (lisse un pic isole). 'up' = minimum."""
    merged = {}
    for key in ("up", "cpu", "latency_ms", "error", "traffic"):
        vals = [s[key] for s in samples if s.get(key) is not None]
        if not vals:
            merged[key] = None
        else:
            merged[key] = min(vals) if key == "up" else statistics.median(vals)
    errs = [s.get("error_msg") for s in samples if s.get("error_msg")]
    merged["error_msg"] = errs[-1] if errs and len(errs) == len(samples) else None
    return merged


def collect_samples(n=3, interval=5, base=None, sleep=time.sleep):
    samples = []
    for i in range(max(1, n)):
        samples.append(collect(base))
        if i < n - 1:
            sleep(interval)
    return aggregate(samples)


if __name__ == "__main__":
    for k, v in collect().items():
        print(f"{k}: {v}")
