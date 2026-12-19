# TP 2 — NOC Dashboard : dashboard, seuils et réponses

Groupe X · AfriOps AI · mesures du 6 décembre 2026, ~16:02 (un générateur de trafic actif)
Statut : **brouillon à valider par le groupe**. Les seuils sont des **hypothèses pédagogiques**, pas des performances certifiées.

## 1. Fichiers

- `02_Dashboard_Grafana.json` : **export Grafana** (Share > Export > Save to file) du dashboard « AfriOps – Groupe X » enregistré, 8 panneaux, 7 indicateurs. Il référence l'identifiant local de la source de données de cette installation.
- `02_Dashboard_Grafana_import.json` : version d'origine, **portable** : à l'import, Grafana demande de choisir la source de données.
- Pour réimporter sur une autre installation : Grafana > Dashboards > New > Import > Upload JSON avec le fichier `_import`, puis choisir la source **Prometheus** (URL `http://prometheus:9090`), pas `prometheus-1`.

- `02_dashboard_capture.png` : capture du dashboard avec le trafic actif.
- Atelier 2B (alerte) : `02_Alerting_PaymentErrors.md` (rapport), `02_alerte_chronologie.txt` (preuves horodatées), `02_test_alerte.sh` (script du test) et `02_alerts_extra.yml` (règles proposées, non déployées).

## 2. Collecte vérifiée

- http://localhost:9090/targets : job `payment`, `UP`, `http://payment:8000/metrics`, aucune erreur.
- Labels réellement présents dans `/metrics` : `afriops_requests_total{service="payment",status="success|error"}` et `afriops_latency_seconds_*{service="payment"}`. Aucune métrique inventée.

## 3. Valeurs mesurées (point de référence du lab)

| Indicateur | Requête | Mesure |
|---|---|---|
| Collecte | `up{job="payment"}` | 1 |
| Débit | `sum(rate(afriops_requests_total{service="payment"}[1m]))` | 0,71 req/s (un générateur, fenêtre de 1 min pas encore pleine) |
| Succès sur 5 min | `sum(increase(afriops_requests_total{service="payment",status="success"}[5m]))` | ≈ 39,7 (estimation) |
| Erreurs sur 5 min | même requête, `status="error"` | 0 |
| Latence P95 | `1000 * histogram_quantile(0.95, sum by (le) (rate(afriops_latency_seconds_bucket[5m])))` | 76 ms |
| Latence moyenne | `1000 * sum(rate(..._sum[5m])) / sum(rate(..._count[5m]))` | 39 ms |
| CPU | `100 * rate(process_cpu_seconds_total[1m])` | 2,6 % d'un cœur |
| Mémoire | `process_resident_memory_bytes / 1024 / 1024` | 88 Mio (70 Mio au repos) |
| Taux d'erreur | `100 * (sum(rate(...error...[1m])) or vector(0)) / (sum(rate(...[1m])) > 0)` | 0 % |

## 4. Matrice des seuils

| Indicateur | Warning | Critical | Durée avant alerte | Justification |
|---|---|---|---|---|
| Collecte (`up`) | 1 collecte manquée (~5 s) | `up == 0` pendant 30 s | 30 s | Indicateur binaire : pas de zone intermédiaire. 30 s (6 collectes) évite les fausses alertes sur un redémarrage |
| CPU (% d'un cœur) | > 70 % | > 85 % | 5 min / 2 min | Garde de la marge avant saturation d'un cœur. Mesure actuelle : 2,6 % |
| Mémoire (Mio) | > 200 | > 400 | 10 min | ≈ 2× et 4–5× la mesure actuelle (70–88 Mio). **Hypothèse** : le kit ne pose aucune limite. En vrai, surveiller aussi la croissance dans le temps (fuite) |
| Débit (req/s) | > 32 (80 % de 40 TPS) | > 40 | 5 min / 2 min | 40 TPS est une cible **fictive** du scénario, non mesurée. Un débit tombant à 0 alors que du trafic est attendu est aussi un signal (panne en amont ou perte de visibilité) |
| Succès (nb sur 5 min) | < 80 % de la valeur attendue | 0 alors que du trafic est attendu | 2 min | Un compteur n'a de sens que rapporté au trafic attendu. Une série absente ne veut pas dire zéro : traiter « pas de données » séparément |
| Latence P95 | > 500 ms | > 1000 ms | 5 min / 2 min | P95 mesuré : 76 ms. Le client Payment abandonne à 4 s : 1 s alerte bien avant les timeouts |
| Taux d'erreur | > 5 % | > 10 % | 2 min / 1 min | Seuils du TP 7. Ils sont **bien plus lâches que le SLA 99,95 %** (0,05 % d'erreurs) : à discuter |

Remarque sur la règle existante `PaymentErrors` (`increase(...{status="error"}[1m]) > 0 for 5s`) : elle se déclenche à la **première** erreur. Elle est très sensible (bruit, par exemple un wallet inconnu comme `/payment/999`) et non pondérée par le trafic. Une règle fondée sur un taux d'erreur serait plus fiable.

## 5. Réponses aux questions de groupe

**Pourquoi `UP = 1` ne garantit-il pas un paiement réussi ?** `up` indique seulement que Prometheus a pu lire `/metrics` de Payment. Si PostgreSQL ou Customer est arrêté, Payment répond toujours à `/metrics` et à `/health` (valeur fixe), donc `up = 1`, alors que les paiements renvoient 503.

**Quelle différence entre P95 et moyenne ?** La moyenne (39 ms) lisse les cas lents. Le P95 (76 ms) dit que 5 % des paiements sont plus lents que cette valeur : il révèle la queue de distribution que ressentent les clients les plus mal servis.

**Quels KPI pour le DG, lesquels pour le NOC ?**
- DG : taux de succès / disponibilité face au SLA, transactions affectées, nombre et durée des incidents, impact business.
- NOC : `up`, P95, CPU, mémoire, débit, taux d'erreur par service, alertes en cours.

## 6. À compléter par le groupe

- [ ] Importer le dashboard, capturer les panneaux alimentés (trafic actif) et la capture de `/targets`
- [ ] Exporter le JSON final depuis Grafana après vos modifications
- [ ] Valider ou ajuster les seuils, nommer un responsable par alerte
