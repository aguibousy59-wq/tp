# TP 2 – NOC Dashboard et alertes

## 1. Importer le dashboard
Grafana (http://localhost:3000) > Dashboards > New > **Import** > charger `AfriOps_Dashboard.json` > choisir la source **Prometheus** > Import.
Le dashboard n'a pas pu être créé automatiquement : le mot de passe admin de Grafana n'est plus `admin`. Grafana n'a pas de volume persistant : réexporter le JSON avant `docker compose down` si vous le modifiez.

## 2. Requêtes validées sur Prometheus (trafic actif)

| Indicateur | Requête | Valeur mesurée |
|---|---|---|
| Collecte | `up{job="payment"}` | 1 |
| CPU (% d'un cœur) | `100 * rate(process_cpu_seconds_total{job="payment"}[1m])` | 2,9 |
| Mémoire (Mio) | `process_resident_memory_bytes{job="payment"} / 1024 / 1024` | 72,8 |
| Débit (req/s) | `sum(rate(afriops_requests_total{service="payment"}[1m]))` | 0,45 |
| Succès sur 5 min | `sum(increase(afriops_requests_total{service="payment",status="success"}[5m]))` | 27 |
| Latence P95 (ms) | `1000 * histogram_quantile(0.95, sum by (le) (rate(afriops_latency_seconds_bucket[5m])))` | 239 |
| Taux d'erreur (%) | `100 * (sum(rate(afriops_requests_total{status="error"}[1m])) or vector(0)) / (sum(rate(afriops_requests_total[1m])) > 0)` | 0 |

## 3. Matrice des seuils (hypothèses pédagogiques)

| Indicateur | Warning | Critical | Durée avant alerte | Justification |
|---|---|---|---|---|
| Collecte | – | `up == 0` | 30 s | Sans collecte on est aveugle ; 30 s évite un faux positif sur un scrape raté |
| CPU | > 70 % | > 85 % | 5 min | Aligné sur les règles du TP 7 ; marge avant saturation |
| Mémoire | > 256 Mio | > 400 Mio | 5 min | Base mesurée ≈ 55-73 Mio ; un facteur 4 signale une fuite |
| Débit | < 0,2 req/s (trafic attendu absent) | 0 | 2 min | Une chute de trafic peut signaler une panne en amont |
| Succès | < 95 % | < 90 % | 2 min | Cible SLA 99,95 % : sous 90 % l'impact est majeur |
| Latence P95 | > 500 ms | > 1000 ms | 5 min | Mesuré ≈ 240 ms ; 1 s = expérience dégradée |
| Taux d'erreur | > 5 % | > 10 % | 1 min | Seuils identiques au moteur de décision du TP 7 |

## 4. Test d'alerte contrôlé (wallet arrêté)

Chronologie complète : `test_alerte_chronologie.txt`.

| Heure | Événement |
|---|---|
| 15:38:17 | Arrêt de wallet, aucune alerte |
| 15:38:31 | Première erreur comptée (compteur 3 → 6) |
| 15:39:43 | Redémarrage de wallet ; 20 erreurs cumulées, paiement de contrôle = 200 |
| ≈ 15:40:00 | `PaymentErrors` passe en **Pending** |
| ≈ 15:40:50 | `PaymentErrors` passe en **Firing** |
| > 15:41:31 | Toujours Firing, alors que le service est rétabli depuis 1 m 45 |

**Constats**
1. **Détection tardive** : ≈ 90 s entre la première erreur et l'état Pending, alors que `for: 5s`. Cause : `evaluation_interval` absent de `prometheus.yml`, donc **1 minute par défaut**. Il faut deux évaluations pour aller de Pending à Firing.
2. **Retour à la normale lent** : la règle utilise `increase(...[1m])`. Tant que des erreurs restent dans la fenêtre glissante, l'alerte reste Firing. Elle s'éteint après la fenêtre et la prochaine évaluation.
3. L'alerte est **déclenchée par un compteur**, donc elle signale « des erreurs sont arrivées », pas « le service est encore en panne ».

**Recommandation** : ajouter `evaluation_interval: 10s` dans la section `global` de `prometheus.yml` (non modifié ici, pour ne pas changer le kit sans votre accord).

## 5. Alertes supplémentaires proposées

| Alerte | Expression | Durée | Criticité | Responsable | Faux positif |
|---|---|---|---|---|---|
| PaymentDown | `up{job="payment"} == 0` | 30 s | Critique | SRE | Redémarrage planifié |
| LatenceP95Haute | `histogram_quantile(0.95, sum by (le)(rate(afriops_latency_seconds_bucket[5m]))) > 1` | 5 min | Warning | SRE | Pic ponctuel de charge |
| TauxErreurEleve | taux d'erreur du §2 `> 10` | 1 min | Critique | SRE + Lead | Faible trafic (division par un petit débit) |

La règle existante est valide : `promtool check rules` → `SUCCESS: 1 rules found`.

## 6. Questions de groupe
- **UP = 1 ne garantit pas un paiement réussi** : il prouve seulement que Prometheus a lu `/metrics` de Payment. Avec la base arrêtée, UP restait à 1 pendant que les paiements échouaient (503).
- **P95 vs moyenne** : le P95 montre ce que vivent les 5 % de clients les plus lents ; la moyenne masque les pics.
- **KPI pour le DG** : disponibilité, taux de succès, taux d'erreur, latence P95. **Réservés au NOC** : CPU, mémoire, état des cibles, débit détaillé.
