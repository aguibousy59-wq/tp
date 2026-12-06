# TP 3 – Performance et capacité

Mesures réelles du laboratoire (1 hôte, Docker, 1 conteneur par service). Chaque générateur est `traffic.py` : 60 requêtes séquentielles, ~1 par seconde. Scénarios séparés de 60 s. Données brutes : `resultats_charge.csv`.

## 1. Résultats mesurés

| Indicateur | 1 générateur | 3 générateurs | 5 générateurs |
|---|---|---|---|
| Durée du scénario | 65 s | 66 s | 68 s |
| Requêtes | 60 | 180 | 300 |
| **Requêtes/s** | **0,92** | **2,73** | **4,41** |
| Taux de succès | 100 % | 100 % | 100 % |
| Erreurs | 0 | 0 | 0 |
| CPU payment (moyenne, % d'un cœur) | 4,4 | 11,6 | 21,3 |
| CPU payment (`docker stats`, instantané) | 3,9 | 13,5 | 42,8 |
| Mémoire payment (Mio) | 75 | 79 | 97 |
| Latence P95 (ms) | 205 | 189 | 223 |

Méthode : débit = delta des compteurs `afriops_requests_total` / durée ; CPU et P95 sur une fenêtre couvrant le scénario ; les `docker stats` sont pris 35 s après le début (valeur instantanée, donc plus variable que la moyenne Prometheus).

## 2. Lecture

- Le débit est **proportionnel** au nombre de générateurs (≈ 0,9 req/s chacun) : le système n'est pas saturé.
- La **latence P95 reste stable (190-225 ms)** : pas de dégradation visible jusqu'à 4,4 req/s.
- Le **CPU de payment croît plus vite que le débit** (×5 de 1 à 5 générateurs pour ×4,8 de débit), et la mémoire monte de 75 à 97 Mio. C'est le conteneur le plus sollicité : chaque paiement déclenche deux appels synchrones.
- wallet, customer et db restent sous 2 % de CPU (db ponctuellement 7,7 %).
- **Goulot probable : le service payment** (appels HTTP séquentiels vers customer puis wallet). Expérience de vérification : placer 10 puis 20 générateurs et observer à quel niveau le P95 décolle, ou profiler payment.

## 3. Limites : ce test ne certifie pas 40 TPS

- Le maximum testé est **4,4 req/s, soit 11 % de la cible de 40 TPS**.
- Une extrapolation linéaire du CPU (≈ 4,8 % d'un cœur par req/s) donnerait **environ 190 % d'un cœur à 40 TPS**, c'est-à-dire au moins 2 cœurs pour payment seul. Ce n'est qu'une **hypothèse**, car le comportement n'est pas forcément linéaire (contention, pool de connexions, un seul worker uvicorn).
- Les générateurs sont séquentiels et partagent la machine de test. Un test fiable nécessite un outil de charge dédié (k6, Locust) et des paliers jusqu'à saturation.

Repère métier : 150 000 transactions/jour représentent en moyenne **1,74 TPS** ; la cible de 40 TPS correspond à un facteur de pointe d'environ ×23.

## 4. Budget d'indisponibilité (30 jours)

Formules : minutes = 30 × 24 × 60 × (1 − SLA/100) ; transactions affectées = 150 000 × 30 × (1 − SLA/100).

| SLA | Indisponibilité autorisée / 30 j | Transactions affectées (trafic uniforme) |
|---|---|---|
| 99,5 % | 216 min (3 h 36) | 22 500 |
| 99,9 % | 43,2 min | 4 500 |
| **99,95 % (cible)** | **21,6 min** | **2 250** |
| 99,99 % | 4,3 min | 450 |

Limites de ce calcul : le trafic réel n'est pas uniforme (une panne en heure de pointe touche beaucoup plus de transactions), les clients retentent (effet de rafale à la reprise), et la reprise elle-même consomme du budget.

**Lien avec nos mesures** : l'incident du TP 1 (db arrêtée pendant ≈ 3 h) dépasserait à lui seul le budget d'un SLA de 99,5 %. Un RTO de 30 min consomme **tout le budget mensuel à 99,95 %** (21,6 min) en un seul incident.

## 5. Recommandations de capacité

1. **Mesurer avant d'investir** : relancer un test par paliers (10, 20, 40 générateurs) pour trouver le point de saturation réel.
2. **Passer payment à plusieurs réplicas** derrière un répartiteur ; c'est le composant le plus chargé.
3. **Rendre les appels customer/wallet parallèles ou asynchrones** pour réduire la latence unitaire.
4. **Supprimer le SPOF base de données** (réplique PostgreSQL) : c'est le principal risque pour le SLA.
5. **Alerter sur le P95 et le CPU** (voir seuils du TP 2) pour agir avant la saturation.

## 6. Arbitrage budget fictif (60 M FCFA)

Options : A optimisation applicative 20 M, B redondance DB 35 M, C observabilité 15 M, D capacité supplémentaire 30 M.

**Proposition : A + B = 55 M** (reste 5 M de réserve).
- **B** traite le risque le plus lourd pour le SLA (SPOF base, incident du TP 1).
- **A** traite le goulot probable (payment), moins cher que d'acheter de la capacité.
- **C** est déjà partiellement couverte (Prometheus, Grafana, règle d'alerte) ; le gain principal est un réglage (`evaluation_interval`), presque gratuit.
- **D** est reportée : inutile tant que le point de saturation n'est pas mesuré.

Critères de validation : test de charge à ≥ 40 TPS avec P95 < 1 s et 0 % d'erreur ; bascule de la base en moins de 30 min avec perte < 5 min. Aucun gain chiffré n'est annoncé : ils restent à démontrer par ces tests.
