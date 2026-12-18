"""TP3 - Graphiques charge/latence et charge/erreurs a partir de resultats_paliers.csv.

Le palier 20 clients du premier passage a subi un blocage d'environ 16 s
(non reproduit). Il est remplace par la moyenne des deux rejeux (rejeu1.csv,
rejeu2.csv) dans les courbes, et reste visible sur le graphique des erreurs.
Sortie : graphique_charge_latence.png, graphique_charge_erreurs.png,
         resultats_paliers_final.csv
"""
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CIBLE_TPS, LIMITE_P95_MS = 40, 1000
BLEU, ORANGE, ROUGE, GRIS = "#2a6fb0", "#d97a1c", "#c0392b", "#6b7280"


def lire(nom):
    with open(nom, newline="", encoding="utf-8") as f:
        return [{k: (float(v) if v != "" else v) for k, v in r.items()} for r in csv.DictReader(f)]


brut = lire("resultats_paliers.csv")
rej = lire("rejeu1.csv") + lire("rejeu2.csv")
anomalie = next(r for r in brut if r["clients"] == 20 and r["erreurs"] > 0)

final = []
for r in brut:
    if r is anomalie:
        cles = ("duree_s", "requetes", "req_par_s", "erreurs", "erreurs_pct", "p50_ms", "p95_ms", "p99_ms",
                "cpu_payment_pct", "cpu_customer_pct", "cpu_wallet_pct", "cpu_db_pct")
        moy = {k: round(sum(x[k] for x in rej) / len(rej), 1) for k in cles}
        r = {**r, **moy, "statut": "moyenne de 2 rejeux (palier initial bloque, voir rapport)"}
    else:
        r = {**r, "statut": "mesure"}
    final.append(r)

with open("resultats_paliers_final.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(final[0]))
    w.writeheader()
    w.writerows(final)

x = [r["clients"] for r in final]
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

# 1) charge -> debit et latences
fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2))
a.plot(x, [r["req_par_s"] for r in final], "o-", color=BLEU, lw=2)
a.axhline(CIBLE_TPS, color=GRIS, ls="--", lw=1)
a.text(x[-1], CIBLE_TPS + 3, f"cible {CIBLE_TPS} TPS (hypothese)", ha="right", color=GRIS, fontsize=9)
a.set_xlabel("Clients simultanes")
a.set_ylabel("Debit (requetes/s)")
a.set_title("Le debit sature vers 120 req/s")
a.set_ylim(0, 150)
for r in (final[0], final[4]):
    a.annotate(f"{r['req_par_s']:.0f}", (r["clients"], r["req_par_s"]), textcoords="offset points",
               xytext=(0, 7), ha="center", fontsize=9)

b.plot(x, [r["p50_ms"] for r in final], "o-", color=BLEU, lw=2, label="P50")
b.plot(x, [r["p95_ms"] for r in final], "o-", color=ORANGE, lw=2, label="P95")
b.plot(x, [r["p99_ms"] for r in final], "o-", color=ROUGE, lw=2, label="P99")
b.axhline(LIMITE_P95_MS, color=GRIS, ls="--", lw=1)
b.text(x[0], LIMITE_P95_MS + 25, "limite P95 = 1 s (hypothese)", color=GRIS, fontsize=9)
b.set_xlabel("Clients simultanes")
b.set_ylabel("Latence cote client (ms)")
b.set_title("La latence croit avec la file d'attente")
b.set_ylim(0, 1150)
b.legend(frameon=False, loc="upper left", bbox_to_anchor=(0.0, 0.9))
fig.suptitle("TP3 - Charge par paliers (15 s par palier, laboratoire local)", fontsize=11, y=1.02)
fig.tight_layout()
fig.savefig("graphique_charge_latence.png", dpi=150, bbox_inches="tight")
plt.close(fig)

# 2) charge -> erreurs (palier initial anormal visible)
fig, a = plt.subplots(figsize=(7.5, 4))
pos = list(range(len(brut)))
couleurs = [ROUGE if r is anomalie else BLEU for r in brut]
a.bar(pos, [r["erreurs_pct"] for r in brut], color=couleurs, width=0.6)
a.set_xticks(pos)
a.set_xticklabels([int(r["clients"]) for r in brut])
a.set_xlabel("Clients simultanes (premier passage)")
a.set_ylabel("Erreurs (% des requetes)")
a.set_ylim(0, 5)
a.set_title("Aucune erreur sauf un blocage ponctuel a 20 clients")
i = brut.index(anomalie)
a.annotate("blocage d'environ 16 s,\n20 timeouts, non reproduit\n(2 rejeux : 0 %)",
           (i, anomalie["erreurs_pct"] - 0.15), textcoords="offset points", xytext=(-175, -6),
           fontsize=9, color=ROUGE, ha="left", arrowprops=dict(arrowstyle="-", color=ROUGE))
a.set_xlim(-0.6, len(brut) - 0.4)
fig.tight_layout()
fig.savefig("graphique_charge_erreurs.png", dpi=150, bbox_inches="tight")
print("ok :", [r["req_par_s"] for r in final])
