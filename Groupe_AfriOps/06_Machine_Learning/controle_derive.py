"""TP6 - Contrat de donnees et controle de derive.

1. Valide chaque ligne de telemetrie contre contrat_donnees.json (colonnes, valeurs manquantes,
   bornes, unites). Une ligne invalide est REJETEE, jamais corrigee.
2. Compare la distribution de la telemetrie actuelle a celle de reference (celle qui a servi a
   entrainer model_v1) : PSI par variable + test de Kolmogorov-Smirnov.
3. Peut collecter la telemetrie reelle du laboratoire depuis Prometheus (--collecte N).

Usage :
  python controle_derive.py --collecte 25 --intervalle 2       # collecte puis compare
  python controle_derive.py --actuel telemetry_reelle.csv      # compare un fichier existant
Cible Prometheus : le laboratoire LOCAL (127.0.0.1, evite l'IPv6 de localhost sous Windows).
"""
import argparse
import csv
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from scipy import stats

ICI = Path(__file__).resolve().parent
FENETRE = "30s"   # fenetre de rate() : les echantillons sont pris toutes les quelques secondes
REQUETES = {
    "cpu": f'100*rate(process_cpu_seconds_total{{job="payment"}}[{FENETRE}])',
    "latency_ms": f'1000*histogram_quantile(0.95, sum by (le) (rate(afriops_latency_seconds_bucket[{FENETRE}])))',
    "error_rate": (f'sum(rate(afriops_requests_total{{status="error"}}[{FENETRE}]))'
                   f'/sum(rate(afriops_requests_total[{FENETRE}]))'),
}


def charger_contrat(chemin=ICI / "contrat_donnees.json"):
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


def valider_ligne(ligne, contrat):
    """Liste des violations du contrat pour une ligne (dict). Vide = ligne valide."""
    problemes = []
    for col, regle in contrat["colonnes"].items():
        if col not in ligne or ligne[col] in (None, ""):
            problemes.append(f"{col}: valeur manquante")
            continue
        try:
            v = float(ligne[col])
        except (TypeError, ValueError):
            problemes.append(f"{col}: non numerique ({ligne[col]!r})")
            continue
        if not math.isfinite(v):
            problemes.append(f"{col}: valeur non finie")
        elif v < regle["min"] or v > regle["max"]:
            problemes.append(f"{col}: {v} hors bornes [{regle['min']}, {regle['max']}]")
    return problemes


def valider(lignes, contrat):
    """(lignes valides en float, liste des rejets [(index, problemes)])."""
    ok, rejets = [], []
    for i, l in enumerate(lignes):
        p = valider_ligne(l, contrat)
        if p:
            rejets.append((i, p))
        else:
            ok.append({c: float(l[c]) for c in contrat["colonnes"]})
    return ok, rejets


def psi(reference, actuel, classes=10, eps=1e-4):
    """Population Stability Index. Classes = quantiles de la reference ; extremites ouvertes."""
    ref, cur = np.asarray(reference, float), np.asarray(actuel, float)
    bornes = np.unique(np.quantile(ref, np.linspace(0, 1, classes + 1)))
    if len(bornes) < 3:                      # reference quasi constante : une seule classe utile
        bornes = np.array([ref.min(), ref.max() + 1e-9])
    bornes[0], bornes[-1] = -np.inf, np.inf
    p_ref = np.histogram(ref, bornes)[0] / len(ref)
    p_cur = np.histogram(cur, bornes)[0] / len(cur)
    p_ref, p_cur = np.clip(p_ref, eps, None), np.clip(p_cur, eps, None)
    return float(np.sum((p_cur - p_ref) * np.log(p_cur / p_ref)))


def verdict_psi(valeur, contrat):
    d = contrat["derive"]
    if valeur >= d["psi_significative"]:
        return "SIGNIFICATIVE"
    if valeur >= d["psi_moderee"]:
        return "moderee"
    return "stable"


def comparer(ref_lignes, cur_lignes, contrat):
    """Un resultat par variable. Indetermine si l'echantillon actuel est trop petit."""
    mini = contrat["derive"]["echantillon_minimum"]
    sortie = {}
    for col in contrat["colonnes"]:
        r = [l[col] for l in ref_lignes]
        c = [l[col] for l in cur_lignes]
        if len(c) < mini:
            sortie[col] = {"verdict": "INDETERMINE", "raison": f"{len(c)} lignes valides < {mini}"}
            continue
        d = contrat["derive"]
        classes = int(np.clip(len(c) // 10, d["classes_min"], d["classes_max"]))   # peu de lignes -> peu de classes
        p = psi(r, c, classes)
        ks = stats.ks_2samp(r, c)
        v = verdict_psi(p, contrat)
        if v != "stable" and ks.pvalue >= d["ks_alpha"]:
            v = "incertaine"          # le PSI monte, mais l'ecart n'est pas statistiquement etabli
        sortie[col] = {
            "ref_mediane": round(float(np.median(r)), 3), "ref_min": round(min(r), 3), "ref_max": round(max(r), 3),
            "act_mediane": round(float(np.median(c)), 3), "act_min": round(min(c), 3), "act_max": round(max(c), 3),
            "classes": classes, "psi": round(p, 3), "ks": round(float(ks.statistic), 3),
            "ks_p": float(ks.pvalue), "verdict": v,
        }
    return sortie


def interroger(base, expr, delai=5):
    """Valeur instantanee d'une requete Prometheus, ou None si la serie est absente / non finie."""
    url = base.rstrip("/") + "/api/v1/query?" + urllib.parse.urlencode({"query": expr})
    with urllib.request.urlopen(url, timeout=delai) as r:
        data = json.load(r)
    if data.get("status") != "success" or len(data["data"]["result"]) != 1:
        return None
    v = float(data["data"]["result"][0]["value"][1])
    return v if math.isfinite(v) else None


def collecter(base, n, intervalle):
    lignes = []
    for i in range(n):
        lignes.append({c: interroger(base, q) for c, q in REQUETES.items()})
        if i < n - 1:
            time.sleep(intervalle)
    return lignes


def lire_csv(chemin):
    # utf-8-sig : tolere le BOM ajoute par Excel et PowerShell 5.1 (sinon la 1re colonne s'appelle "\ufeffcpu")
    with open(chemin, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def ecrire_csv(chemin, lignes, colonnes):
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(colonnes))
        w.writeheader()
        w.writerows([{c: ("" if l.get(c) is None else l[c]) for c in colonnes} for l in lignes])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", default=str(ICI / "telemetry.csv"))
    ap.add_argument("--actuel")
    ap.add_argument("--collecte", type=int, default=0)
    ap.add_argument("--intervalle", type=float, default=2.0)
    ap.add_argument("--prom", default="http://127.0.0.1:9090")
    ap.add_argument("--sortie", default="rapport_derive.json")
    a = ap.parse_args(argv)

    contrat = charger_contrat()
    cols = list(contrat["colonnes"])
    if a.collecte:
        brutes = collecter(a.prom, a.collecte, a.intervalle)
        ecrire_csv("telemetry_reelle.csv", brutes, cols)
        print(f"collecte : {len(brutes)} mesures ecrites dans telemetry_reelle.csv")
    elif a.actuel:
        brutes = lire_csv(a.actuel)
    else:
        ap.error("donner --collecte N ou --actuel fichier.csv")

    ref, rej_ref = valider(lire_csv(a.reference), contrat)
    cur, rejets = valider(brutes, contrat)
    print(f"reference : {len(ref)} lignes valides ({len(rej_ref)} rejetees)")
    print(f"actuel    : {len(cur)} lignes valides, {len(rejets)} rejetees sur {len(brutes)}")
    for i, p in rejets[:5]:
        print(f"   rejet ligne {i}: {'; '.join(p)}")

    res = comparer(ref, cur, contrat)
    print(f"\n{'variable':<11}{'ref (mediane)':>14}{'actuel (mediane)':>18}{'PSI':>7}{'KS':>7}   verdict")
    for col, r in res.items():
        if r["verdict"] == "INDETERMINE":
            print(f"{col:<11}  indetermine : {r['raison']}")
        else:
            print(f"{col:<11}{r['ref_mediane']:>14}{r['act_mediane']:>18}{r['psi']:>7}{r['ks']:>7}   {r['verdict']}")
    derive = [c for c, r in res.items() if r["verdict"] == "SIGNIFICATIVE"]
    indet = [c for c, r in res.items() if r["verdict"] == "INDETERMINE"]
    conclusion = ("DERIVE SIGNIFICATIVE sur : " + ", ".join(derive) + " -> ne pas utiliser le modele tel quel"
                  if derive else "verification impossible (echantillon insuffisant)" if indet
                  else "pas de derive significative")
    print("\n" + conclusion)
    Path(a.sortie).write_text(json.dumps(
        {"lignes_valides": len(cur), "rejets": len(rejets), "variables": res, "conclusion": conclusion},
        indent=2, ensure_ascii=False), encoding="utf-8")
    return 1 if derive else 0


if __name__ == "__main__":
    sys.exit(main())
