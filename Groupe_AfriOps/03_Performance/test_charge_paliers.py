"""TP3 - Test de charge par paliers (bibliotheque standard uniquement).

Chaque palier lance N clients simultanes, chacun enchaine des POST /payment/1
sur une connexion persistante pendant DUREE secondes. On mesure cote client :
debit, erreurs, latences p50/p95/p99 ; et pendant le palier, la consommation
des conteneurs (docker stats). Cible : le laboratoire LOCAL uniquement.

Usage : python test_charge_paliers.py [--paliers 1,5,10,20,40,60] [--duree 15]
Sortie : resultats_paliers.csv (un palier par ligne).
"""
import argparse
import csv
import http.client
import statistics
import subprocess
import threading
import time

HOTE, PORT, CHEMIN = "127.0.0.1", 8000, "/payment/1"   # 127.0.0.1 : evite l'IPv6 de localhost
SERVICES = ("payment", "customer", "wallet", "db")


def client(fin, latences, erreurs, verrou):
    """Boucle d'un client : requetes sequentielles jusqu'a l'instant `fin`."""
    conn = http.client.HTTPConnection(HOTE, PORT, timeout=10)
    mes, err = [], 0
    while time.perf_counter() < fin:
        t0 = time.perf_counter()
        try:
            conn.request("POST", CHEMIN)
            rep = conn.getresponse()
            rep.read()
            ok = rep.status == 200
        except Exception:
            ok = False
            conn.close()
            conn = http.client.HTTPConnection(HOTE, PORT, timeout=10)
        dt = time.perf_counter() - t0
        if ok:
            mes.append(dt)
        else:
            err += 1
    conn.close()
    with verrou:
        latences.extend(mes)
        erreurs.append(err)


def cpu_conteneurs():
    """CPU % instantane par service (docker stats). Vide si Docker est indisponible."""
    try:
        sortie = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{.Name}};{{.CPUPerc}}"],
            capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return {}
    res = {}
    for ligne in sortie.splitlines():
        nom, _, pct = ligne.partition(";")
        for s in SERVICES:
            if f"-{s}-" in nom:
                res[s] = float(pct.strip().rstrip("%") or 0)
    return res


def centile(valeurs, p):
    if not valeurs:
        return float("nan")
    v = sorted(valeurs)
    return v[min(len(v) - 1, int(round(p * (len(v) - 1))))]


def palier(n, duree):
    latences, erreurs, verrou = [], [], threading.Lock()
    debut = time.perf_counter()
    fin = debut + duree
    fils = [threading.Thread(target=client, args=(fin, latences, erreurs, verrou)) for _ in range(n)]
    for f in fils:
        f.start()
    time.sleep(duree * 0.6)                 # on prend les ressources en plein palier
    cpu = cpu_conteneurs()
    for f in fils:
        f.join()
    reel = time.perf_counter() - debut
    ok, ko = len(latences), sum(erreurs)
    total = ok + ko
    return {
        "clients": n,
        "duree_s": round(reel, 1),
        "requetes": total,
        "req_par_s": round(total / reel, 1),
        "erreurs": ko,
        "erreurs_pct": round(100 * ko / total, 2) if total else 0,
        "p50_ms": round(1000 * statistics.median(latences), 1) if latences else "",
        "p95_ms": round(1000 * centile(latences, 0.95), 1),
        "p99_ms": round(1000 * centile(latences, 0.99), 1),
        **{f"cpu_{s}_pct": cpu.get(s, "") for s in SERVICES},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paliers", default="1,5,10,20,40,60")
    ap.add_argument("--duree", type=float, default=15)
    ap.add_argument("--pause", type=float, default=5)
    ap.add_argument("--sortie", default="resultats_paliers.csv")
    a = ap.parse_args()

    lignes = []
    for n in [int(x) for x in a.paliers.split(",")]:
        r = palier(n, a.duree)
        lignes.append(r)
        print(f"{n:>3} clients : {r['req_par_s']:>6} req/s | erreurs {r['erreurs_pct']:>5} % | "
              f"p50 {r['p50_ms']} p95 {r['p95_ms']} p99 {r['p99_ms']} ms | "
              f"cpu payment {r['cpu_payment_pct']} %", flush=True)
        time.sleep(a.pause)
    with open(a.sortie, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)
    print("ecrit :", a.sortie)


if __name__ == "__main__":
    main()
