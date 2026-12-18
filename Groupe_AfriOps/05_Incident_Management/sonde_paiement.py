"""TP5 - Sonde de paiement de bout en bout (action n°3 du RCA).

Envoie periodiquement un paiement de test (POST /payment/1, aucun argent reel) et classe le resultat :
  OK    reponse 200 dans le seuil de latence
  SLOW  reponse 200 mais plus lente que --seuil
  FAIL  reponse HTTP differente de 200 (ex. 503 : une dependance est en panne)
  DOWN  pas de reponse (connexion refusee ou delai depasse)
Une ALERTE est emise apres --echecs mesures NON OK consecutives (evite de reagir a un a-coup isole) ;
une REPRISE est consignee au premier OK qui suit. Chaque mesure est ecrite en JSON, une par ligne.
Bibliotheque standard uniquement. Cible : le laboratoire LOCAL (127.0.0.1 evite l'IPv6 de localhost).

Usage : python sonde_paiement.py [--url ...] [--intervalle 5] [--duree 0] [--echecs 2] [--seuil 1.0]
        [--journal sonde_journal.jsonl]     (duree 0 = jusqu'a Ctrl+C)
"""
import argparse
import http.client
import json
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlparse


def classer(statut, latence_s, erreur, seuil_s=1.0):
    """Etat d'une mesure. `erreur` est un texte si aucune reponse n'a ete obtenue."""
    if erreur is not None:
        return "DOWN"
    if statut != 200:
        return "FAIL"
    if latence_s > seuil_s:
        return "SLOW"
    return "OK"


def mesurer(url, delai_s):
    """Un paiement de test. Retourne (statut, latence_s, erreur)."""
    u = urlparse(url)
    t0 = time.perf_counter()
    try:
        conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=delai_s)
        conn.request("POST", u.path or "/")
        rep = conn.getresponse()
        rep.read()
        conn.close()
        return rep.status, time.perf_counter() - t0, None
    except Exception as e:                       # connexion refusee, delai depasse, ...
        return None, time.perf_counter() - t0, f"{type(e).__name__}"


class Suivi:
    """Compte les echecs consecutifs et decide des evenements ALERTE / REPRISE."""

    def __init__(self, echecs_max):
        self.echecs_max, self.consecutifs, self.en_alerte = echecs_max, 0, False

    def ajouter(self, etat):
        if etat == "OK":
            self.consecutifs = 0
            if self.en_alerte:
                self.en_alerte = False
                return "REPRISE"
            return None
        self.consecutifs += 1
        if not self.en_alerte and self.consecutifs >= self.echecs_max:
            self.en_alerte = True
            return "ALERTE"
        return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000/payment/1")
    ap.add_argument("--intervalle", type=float, default=5.0)
    ap.add_argument("--duree", type=float, default=0.0)
    ap.add_argument("--echecs", type=int, default=2)
    ap.add_argument("--seuil", type=float, default=1.0)
    ap.add_argument("--delai", type=float, default=6.0, help="delai max d'une mesure (> 4 s de payment)")
    ap.add_argument("--journal", default="sonde_journal.jsonl")
    a = ap.parse_args(argv)

    suivi, debut = Suivi(a.echecs), time.time()
    with open(a.journal, "a", encoding="utf-8") as f:
        try:
            while a.duree <= 0 or time.time() - debut < a.duree:
                cycle = time.time()
                statut, lat, err = mesurer(a.url, a.delai)
                etat = classer(statut, lat, err, a.seuil)
                evt = suivi.ajouter(etat)
                ligne = {"t": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "etat": etat,
                         "http": statut, "latence_ms": round(lat * 1000), "erreur": err, "evenement": evt}
                f.write(json.dumps(ligne) + "\n")
                f.flush()
                print(f"{ligne['t'][11:23]} {etat:<5} http={statut} {ligne['latence_ms']:>5} ms"
                      + (f"  >>> {evt}" if evt else ""), flush=True)
                time.sleep(max(0.0, a.intervalle - (time.time() - cycle)))
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
