"""TP4 - Schema d'architecture DR (proposition, non deployee par le kit).
Sortie : DR_Architecture.png et DR_Architecture.pdf
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

BLEU, BLEU_C = "#2a6fb0", "#e6f0fa"
VERT, VERT_C = "#2e8b57", "#e8f5ee"
GRIS, ORANGE, ROUGE = "#6b7280", "#d97a1c", "#c0392b"

fig, ax = plt.subplots(figsize=(11, 7.2))
ax.set_xlim(0, 100)
ax.set_ylim(-2.5, 72)
ax.axis("off")


def boite(x0, y0, x1, y1, texte, fond="#ffffff", bord=GRIS, taille=9, gras=False, style="round,pad=0.25,rounding_size=0.8"):
    ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, boxstyle=style, fc=fond, ec=bord, lw=1.4))
    ax.text((x0 + x1) / 2, (y0 + y1) / 2, texte, ha="center", va="center", fontsize=taille,
            fontweight="bold" if gras else "normal", color="#1b2b3a")


def fleche(p, q, couleur="#1b2b3a", style="-|>", pointille=False, lw=1.4):
    ax.annotate("", xy=q, xytext=p,
                arrowprops=dict(arrowstyle=style, color=couleur, lw=lw, ls="--" if pointille else "-",
                                shrinkA=0, shrinkB=0))


def spof(x, y, n):
    ax.text(x, y, str(n), ha="center", va="center", fontsize=9, fontweight="bold", color="white",
            bbox=dict(boxstyle="circle,pad=0.25", fc=ORANGE, ec="none"))


ax.text(50, 70.8, "TP4 - Architecture de reprise apres sinistre (proposition)", ha="center", fontsize=12.5, fontweight="bold", color="#0e2a47")

boite(41, 63, 59, 67.5, "Clients", fond="#f1f5f9")
boite(34, 54.5, 66, 60, "DNS / GSLB\ncontrole de sante + bascule", fond="#fdf1dc", bord=ORANGE, taille=8.5)
fleche((50, 63), (50, 60.2))
spof(35.5, 59.2, 1)

# Sites
boite(2, 13, 44, 51, "", fond=BLEU_C, bord=BLEU, style="round,pad=0.3,rounding_size=1.2")
ax.text(4, 48.6, "SITE PRINCIPAL (actif)", ha="left", fontsize=9.5, fontweight="bold", color=BLEU)
boite(56, 13, 98, 51, "", fond=VERT_C, bord=VERT, style="round,pad=0.3,rounding_size=1.2")
ax.text(96, 48.6, "SITE DE SECOURS (passif)", ha="right", fontsize=9.5, fontweight="bold", color=VERT)

for dx, c, lb, app, pg, pgtxt in ((0, BLEU, "Load balancer actif", "payment x2  |  customer x2  |  wallet x2",
                                    "PostgreSQL PRIMARY", "ecritures"),
                                   (54, VERT, "Load balancer en attente", "memes applications (demarrees, sans trafic)",
                                    "PostgreSQL STANDBY", "lecture seule, promu en cas de bascule")):
    boite(6 + dx, 40.5, 40 + dx, 45.5, lb, bord=c, taille=8.5)
    boite(6 + dx, 31.5, 40 + dx, 37.5, app, bord=c, taille=7.8)
    boite(6 + dx, 22, 40 + dx, 28.5, pg + "\n" + pgtxt, bord=c, taille=8.2, gras=False)
    boite(6 + dx, 15, 40 + dx, 19.5, "Prometheus + Grafana", bord=c, taille=8.2)
    fleche((23 + dx, 40.5), (23 + dx, 37.7), c)
    fleche((23 + dx, 31.5), (23 + dx, 28.7), c)

fleche((50, 54.5), (23, 45.9), BLEU)
fleche((50, 54.5), (77, 45.9), VERT, pointille=True)
ax.text(36.5, 51.6, "trafic nominal", fontsize=7.5, color=BLEU, ha="center", rotation=0)
ax.text(66, 51.6, "apres bascule", fontsize=7.5, color=VERT, ha="center")

# Replication
fleche((40.2, 25.2), (59.8, 25.2), ROUGE, lw=2)
ax.text(50, 27, "replication\nstreaming (WAL)", ha="center", fontsize=7.5, color=ROUGE)
spof(50, 23.2, 2)
# Supervision croisee
fleche((40.2, 17.3), (59.8, 17.3), GRIS, style="<|-|>", pointille=True)
ax.text(50, 18.4, "supervision\ncroisee", ha="center", fontsize=7.2, color=GRIS)

# Stockage hors site
boite(32, 2, 82, 8.3, "Stockage hors site chiffre : archives WAL + dumps (retention 7 j / 4 sem)", fond="#f1f5f9", taille=8.3)
fleche((20, 15), (38, 8.4), "#1b2b3a")
ax.text(19, 11.2, "WAL + dumps", fontsize=7.5, ha="center")
fleche((76, 8.4), (84, 15), GRIS, pointille=True)
ax.text(92.5, 8.6, "test de restauration\nmensuel", fontsize=7.5, ha="center", color=GRIS)

# Legende SPOF
ax.text(1, 10.4, "SPOF residuels", fontsize=8.5, fontweight="bold", color=ORANGE)
spof(1.8, 7.6, 1); ax.text(3.6, 7.6, "DNS / GSLB", fontsize=8, va="center")
spof(1.8, 4.9, 2); ax.text(3.6, 4.9, "lien de replication (retard = perte)", fontsize=8, va="center")
spof(1.8, 2.2, 3); ax.text(3.6, 2.2, "decision de bascule", fontsize=8, va="center")
ax.text(99, -1.4, "Proposition : le kit ne deploie ni replication ni site de secours.", ha="right", fontsize=7.2, color=GRIS, style="italic")

fig.savefig("DR_Architecture.png", dpi=150, bbox_inches="tight", facecolor="white")
fig.savefig("DR_Architecture.pdf", bbox_inches="tight", facecolor="white")
print("ok")
