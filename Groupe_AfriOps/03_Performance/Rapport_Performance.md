# TP 3 – Performance et capacité (version améliorée)

Mesures réelles du laboratoire local (1 hôte de 12 cœurs logiques, Docker, 1 conteneur par service). Deux séries de mesures :

1. **Générateurs du kit** (`traffic.py`, ~1 req/s chacun, 1 / 3 / 5 générateurs) : `resultats_charge.csv`.
2. **Test par paliers** (nouveau, `test_charge_paliers.py`) : de 1 à 60 clients simultanés, 15 s par palier, jusqu'à la saturation : `resultats_paliers.csv`, `rejeu1.csv`, `rejeu2.csv`, `resultats_paliers_final.csv`.

## 1. Ce qui a changé par rapport à la première version

| Constat de la première version | Correction |
|---|---|
| Test limité à 4,4 req/s (11 % de la cible de 40 TPS) : la capacité n'était **pas mesurée** | Test par paliers jusqu'à 60 clients : **la saturation est maintenant mesurée** (≈ 120 req/s) |
| « Au moins 2 cœurs pour payment à 40 TPS » (extrapolation linéaire) | **Hypothèse infirmée par la mesure** : 40 req/s sont atteints avec 1 à 2 clients, avec un P95 de 35 à 41 ms |
| « Goulot probable : payment », non vérifié | La chaîne `payment` → `wallet` → `db` sature **ensemble** ; causes dans le code identifiées (§4) |
| Graphiques charge/latence et charge/erreurs manquants | `graphique_charge_latence.png`, `graphique_charge_erreurs.png` (script `graphiques_charge.py`) |

## 2. Série 1 : générateurs séquentiels du kit

| Indicateur | 1 générateur | 3 générateurs | 5 générateurs |
|---|---|---|---|
| Durée du scénario | 65 s | 66 s | 68 s |
| Requêtes | 60 | 180 | 300 |
| **Requêtes/s** | **0,92** | **2,73** | **4,41** |
| Taux de succès | 100 % | 100 % | 100 % |
| CPU payment (moyenne, % d'un cœur) | 4,4 | 11,6 | 21,3 |
| Mémoire payment (Mio) | 75 | 79 | 97 |
| Latence P95 (ms) | 205 | 189 | 223 |

Méthode : débit = delta des compteurs `afriops_requests_total` / durée ; CPU et P95 sur une fenêtre couvrant le scénario. **Ces latences (~200 ms) sont plus élevées que celles de la série 2 (~40 ms)** parce que `traffic.py` appelle l'API par `localhost` : sous Windows, la tentative IPv6 coûte environ 2 s par requête (voir TP 7). La série 2 utilise `127.0.0.1`. Les deux séries ne sont donc pas comparables en latence, seulement en tendance.

## 3. Série 2 : test par paliers (nouveau)

![Débit et latences par palier](graphique_charge_latence.png)

| Clients | Débit (req/s) | Erreurs | P50 (ms) | P95 (ms) | P99 (ms) | CPU payment | CPU wallet | CPU db |
|---|---|---|---|---|---|---|---|---|
| 1 | 34,8 | 0 % | 27 | 35 | 43 | 55 % | 25 % | 15 % |
| 2 | 58,9 | 0 % | 32 | 41 | 52 | 97 % | 50 % | 32 % |
| 3 | 80,9 | 0 % | 36 | 49 | 59 | 143 % | 71 % | 38 % |
| 5 | 113,3 | 0 % | 42 | 68 | 80 | 234 % | 117 % | 58 % |
| 10 | 122,5 | 0 % | 76 | 123 | 164 | 357 % | 185 % | 80 % |
| 20 (moy. de 2 rejeux) | 119,9 | 0 % | 154 | 250 | 377 | 368 % | 150 % | 73 % |
| 40 | 111,8 | 0 % | 342 | 571 | 747 | 395 % | 197 % | 98 % |
| 60 | 110,8 | 0 % | 513 | 820 | 878 | 382 % | 184 % | 98 % |

CPU en % d'un cœur selon `docker stats` (instantané pris à 60 % du palier).

**Lecture**

- **Capacité mesurée : environ 120 req/s**, atteinte dès 5 à 10 clients. Au-delà, le débit ne monte plus (il baisse légèrement, 111 req/s) et la latence croît presque linéairement : c'est une file d'attente.
- **La cible de 40 TPS est atteinte avec 1 à 2 clients** (35 puis 59 req/s) avec un P95 de 35 à 41 ms. La marge est d'environ **×3** jusqu'à la saturation, et d'environ **×70** par rapport au trafic moyen de 1,74 TPS.
- **Cohérence des mesures** (loi de Little : latence moyenne ≈ clients / débit) : à 20 clients, 20 / 120 ≈ 167 ms pour un P50 mesuré de 154 ms ; à 60 clients, 60 / 111 ≈ 540 ms pour 513 ms. L'ordre de grandeur est bon.
- Le P95 reste **sous 1 s** même à 60 clients (820 ms), mais il s'approche de la limite : la zone saturée n'est pas une zone de fonctionnement acceptable.

## 4. Où se trouve le goulot

Au plateau, `payment` (~390 %), `wallet` (~190 %) et `db` (~98 %) sont tous très sollicités, alors que `customer` reste à ~24 %. **Aucun service ne se détache seul** : on ne peut pas désigner un composant unique à partir de ces mesures. Le code ([app.py](../../app.py)) donne deux causes plausibles :

- **`wallet` ouvre une nouvelle connexion PostgreSQL à chaque requête** (`psycopg.connect` dans la fonction, sans pool). Chaque requête paie l'établissement de la connexion et un processus serveur PostgreSQL : cela explique le CPU de `db` proche d'un cœur plein.
- **`payment` appelle `httpx.get` sans client partagé**, donc sans connexion persistante, deux fois par paiement (customer puis wallet), dans des fonctions synchrones exécutées par un pool de threads (40 par défaut) d'un **seul** processus uvicorn.

Ce sont des **hypothèses étayées par le code et par le profil de CPU**, non des preuves : je n'ai pas modifié le kit pour tester un pool de connexions. L'expérience de vérification est simple : introduire un pool dans `wallet` et un `httpx.Client` partagé dans `payment`, puis rejouer `test_charge_paliers.py`.

## 5. Un incident non expliqué pendant le test

![Erreurs par palier](graphique_charge_erreurs.png)

Lors du premier passage, le palier à 20 clients a duré 31,5 s au lieu de 15 s : débit moyen 17 req/s, **20 erreurs (3,7 %)**, soit exactement un timeout de 10 s par client, et un CPU de tous les services proche de zéro au moment du relevé. Autrement dit, **les 20 clients ont été bloqués ensemble pendant environ 16 s**.

- **Non reproduit** : deux rejeux du même palier donnent 119 et 120 req/s, 0 % d'erreur.
- Les conteneurs n'ont pas redémarré et les journaux des services ne montrent aucune erreur.
- **Cause inconnue.** Pistes non vérifiées : un blocage de la couche réseau de Docker Desktop sous Windows, une activité de l'hôte (antivirus, mise en veille de WSL), ou une saturation transitoire. Je n'ai pas d'élément pour trancher.
- Dans les tableaux et les courbes, ce palier est remplacé par la moyenne des deux rejeux ; la mesure d'origine est conservée dans `resultats_paliers.csv` et visible sur le graphique ci-dessus.

Enseignement pour l'exploitation : un blocage de plusieurs secondes sans erreur applicative est exactement le type d'événement que seule une sonde de bout en bout (TP 5) détecterait.

## 6. Limites : ce test ne certifie toujours pas 40 TPS en production

- **Le générateur tourne sur la même machine** que le laboratoire et lui prend du CPU : la capacité réelle est probablement un peu supérieure, mais je ne sais pas de combien.
- **Le paiement est simulé** : aucune écriture en base (lecture du solde seulement), pas de latence réseau, pas de TLS. Une vraie transaction coûte davantage.
- **Paliers de 15 s seulement** : pas de test d'endurance (fuites mémoire, pool saturé, dérive).
- Les **CPU de `docker stats` dépassent 100 %** (jusqu'à ~395 % pour payment), ce qui surprend pour un seul processus Python. Je n'ai pas élucidé pourquoi ; ces valeurs servent à comparer les services entre eux, pas à dimensionner des cœurs.
- Une seule machine, un seul lancement complet : les chiffres donnent un ordre de grandeur, pas un intervalle de confiance.

Repère métier : 150 000 transactions/jour représentent en moyenne **1,74 TPS** ; la cible de 40 TPS correspond à un facteur de pointe d'environ ×23.

## 7. Budget d'indisponibilité (30 jours)

Formules : minutes = 30 × 24 × 60 × (1 − SLA/100) ; transactions affectées = 150 000 × 30 × (1 − SLA/100).

| SLA | Indisponibilité autorisée / 30 j | Transactions affectées (trafic uniforme) |
|---|---|---|
| 99,5 % | 216 min (3 h 36) | 22 500 |
| 99,9 % | 43,2 min | 4 500 |
| **99,95 % (cible)** | **21,6 min** | **2 250** |
| 99,99 % | 4,3 min | 450 |

Limites : le trafic réel n'est pas uniforme (une panne en heure de pointe touche beaucoup plus de transactions), les clients retentent (rafale à la reprise), et la reprise consomme du budget.

**Lien avec nos mesures** : l'incident du TP 1 (db arrêtée ≈ 3 h) dépasserait à lui seul le budget d'un SLA de 99,5 %. Un RTO de 30 min consomme **tout le budget mensuel à 99,95 %** en un seul incident. Avec la capacité mesurée, **le risque pour le SLA vient de la disponibilité, pas de la capacité**.

## 8. Recommandations (révisées)

1. **Ne pas acheter de capacité avant d'avoir corrigé la disponibilité** : la capacité mesurée couvre déjà ≈ 3 fois la cible, alors que la base de données reste un point de défaillance unique.
2. **Supprimer le SPOF base de données** (réplique PostgreSQL, bascule testée).
3. **Tester l'optimisation applicative** (pool de connexions dans `wallet`, client HTTP partagé dans `payment`) et mesurer le gain avec `test_charge_paliers.py` : c'est peu coûteux et cela vérifie les hypothèses du §4.
4. **Ajouter une sonde de paiement de bout en bout** et alerter sur le P95 et le CPU (seuils du TP 2), pour détecter un blocage comme celui du §5.
5. **Refaire le test hors de la machine du laboratoire**, avec un outil dédié (k6, Locust), des paliers longs (≥ 10 min) et de vraies écritures.

## 9. Arbitrage budget fictif (60 M FCFA)

Options : A optimisation applicative 20 M, B redondance DB 35 M, C observabilité 15 M, D capacité supplémentaire 30 M.

**Proposition : A + B = 55 M** (réserve 5 M). La mesure **renforce l'option D comme la moins utile** (capacité déjà ≈ ×3 la cible) et confirme B comme priorité.

- **B** traite le risque le plus lourd pour le SLA (SPOF base, incident du TP 1).
- **A** est testable à faible coût (pool de connexions) et améliore la marge ; son gain **reste à mesurer**.
- **C** : gain principal = un réglage (`evaluation_interval`, TP 2) et une sonde de bout en bout ; peut se faire sur la réserve.
- **D** est écartée : la capacité n'est pas le facteur limitant dans ce laboratoire.

Critères de validation : test hors machine à ≥ 40 TPS avec P95 < 1 s et 0 % d'erreur ; bascule de la base en moins de 30 min avec perte < 5 min. Aucun gain chiffré n'est annoncé : ils restent à démontrer par ces tests.

## 10. Reproduire

```powershell
python test_charge_paliers.py --paliers 1,2,3,5,10,20,40,60 --duree 15   # écrit resultats_paliers.csv
python graphiques_charge.py                                               # écrit les graphiques
```

Cible : le laboratoire local uniquement (`127.0.0.1:8000`).
