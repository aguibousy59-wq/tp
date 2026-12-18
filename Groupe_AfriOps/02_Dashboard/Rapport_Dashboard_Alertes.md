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

**Valeurs retenues et écarts avec la proposition de Bathily.** La matrice ci-dessus est celle **retenue** pour le groupe. La proposition de Bathily (`partie_bathily/02_Dashboard_et_seuils.md`, reprise dans la suite de ce dossier) reste publiée telle quelle ; elle diffère sur les points suivants :

| Indicateur | Retenu (ce rapport) | Proposition de Bathily |
|---|---|---|
| Collecte | pas de warning ; `up == 0` en critique | warning dès 1 collecte manquée (~5 s) |
| Mémoire | warning > 256 Mio, durée 5 min | warning > 200 Mio, durée 10 min |
| Débit | alerte si le débit **tombe** sous 0,2 req/s (trafic attendu absent) | alerte si le débit **dépasse** 32 req/s puis 40 req/s (capacité cible) |
| Succès | < 95 % (warning), < 90 % (critique) | < 80 % de la valeur attendue (warning), 0 (critique) |
| Taux d'erreur | durée 1 min | durée 2 min (warning) / 1 min (critique) |

Les deux logiques de débit sont complémentaires : l'une détecte une perte de trafic, l'autre un dépassement de capacité. Elles ne sont pas contradictoires, mais seule la première est retenue ici. Toutes ces valeurs restent des hypothèses pédagogiques.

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

1. **Détection tardive** : ≈ 90 s entre la première erreur et l'état Pending, alors que `for: 5s`. Cause principale : `evaluation_interval` absent de `prometheus.yml`, donc **1 minute par défaut** ; il faut deux évaluations pour aller de Pending à Firing. Ce n'est pas la seule cause : voir le §5, qui teste la correction et mesure ce qui reste.
2. **Retour à la normale lent** : la règle utilise `increase(...[1m])`. Tant que des erreurs restent dans la fenêtre glissante, l'alerte reste Firing. Elle s'éteint après la fenêtre et la prochaine évaluation.
3. L'alerte est **déclenchée par un compteur**, donc elle signale « des erreurs sont arrivées », pas « le service est encore en panne ».

## 5. Correction testée : règles proposées sur une instance Prometheus jetable

La première version de ce rapport recommandait `evaluation_interval: 10s` **sans l'avoir testé**. Cette version le teste, sans modifier le kit : le fichier [alerts_proposees.yml](alerts_proposees.yml) est chargé par une seconde instance Prometheus **jetable** (port 9091, supprimée à la fin), pendant que l'instance du kit (9090) reste inchangée. Script reproductible : [test_alertes_proposees.ps1](test_alertes_proposees.ps1) ; chronologie brute : `test_alertes_proposees.txt`.

**Point technique** : `interval: 10s` au niveau du **groupe** de règles suffit à évaluer les règles toutes les 10 s. Il n'est pas nécessaire de toucher à `global.evaluation_interval` de `prometheus.yml`, donc la correction tient dans un seul fichier de règles.

`promtool check rules` → `SUCCESS: 4 rules found`.

### Résultat (wallet arrêté, 1 paiement/s)

| Événement | Délai après la 1re erreur | Règle |
|---|---|---|
| `PaymentLatencyP95High` → Pending | +10 s | proposée |
| `PaymentErrors` → Pending | +30 s | du kit, évaluée à 10 s |
| `PaymentErrors` → Firing | **+40 s** | du kit, évaluée à 10 s |
| `PaymentErrorRateHigh` → Pending | +30 s | proposée |
| `PaymentErrorRateHigh` → Firing | **+50 s** | proposée (`for: 20s`) |
| Retour à la normale de toutes les alertes | **+130 s après le redémarrage** | fenêtres glissantes |

**Lecture honnête de ces chiffres**

- Le gain est **réel mais moindre qu'attendu** : environ 90 s avant (intervalle de 1 min), 40 s après (Firing de la règle du kit). Les deux mesures ne sont pas strictement comparables (deux exécutions, deux scénarios de trafic) ; c'est un ordre de grandeur, pas une mesure appariée.
- **Pourquoi pas 10 s ?** Pendant la panne, un paiement ne reçoit pas un refus immédiat : il attend le délai de 4 s de `payment` avant d'échouer. Mesuré : **3,9 s par requête en échec** (4 essais : 4,09 / 3,86 / 3,85 / 3,84 s). Avec des clients séquentiels, les erreurs n'arrivent donc qu'environ **une toutes les 4 s**, ce qui retarde les règles à fenêtre glissante. C'est une explication cohérente avec les mesures ; je n'ai pas isolé chaque contribution (cadence de collecte de 5 s, alignement des évaluations, fenêtre `[1m]`).
- **La latence réagit avant les erreurs** (+10 s) : les requêtes lentes sont le premier signe visible. C'est un argument pour surveiller le P95 en plus du taux d'erreur. Réserve : la règle P95 est restée en Pending (`for: 1m`) pendant ce test d'environ 55 s, je n'ai donc **pas observé son passage en Firing**. Elle peut aussi être instable quand le trafic est très faible (le P95 d'un petit nombre de requêtes est peu fiable).
- **Le retour à la normale reste lent (130 s)**, à cause des fenêtres glissantes de 1 et 2 minutes. Ce n'est pas un défaut : c'est le prix d'une alerte qui ne clignote pas.
- Enseignement pour le TP 5 : une panne de dépendance se manifeste d'abord par des **requêtes lentes de 4 s**, pas par des erreurs immédiates. Un client attend 4 s avant de recevoir un 503.

### Alertes proposées (état de validation)

| Alerte | Expression (résumé) | `for` | Criticité | Validation |
|---|---|---|---|---|
| `PaymentErrorRateHigh` | taux d'erreur > 10 %, diviseur non nul | 20 s | Critique | `promtool` OK ; **Firing observé** (+50 s) |
| `PaymentDown` | `up{job="payment"} == 0` | 30 s | Critique | `promtool` OK ; **non déclenchée** (payment n'a pas été arrêté) |
| `PaymentLatencyP95High` | P95 > 1 s sur 2 min | 1 min | Warning | `promtool` OK ; Pending observé, Firing **non observé** |

Responsable proposé : SRE pour les trois, avec le Lead en escalade pour `PaymentErrorRateHigh`. Faux positifs possibles : redémarrage planifié (`PaymentDown`), faible trafic (taux d'erreur et P95 calculés sur très peu de requêtes). Chaque règle porte une annotation `runbook` avec les commandes de diagnostic.

**Reste à faire (non fait ici)** : décider d'adopter ou non ces règles dans le kit, et tester `PaymentDown` en arrêtant payment.

## 6. Questions de groupe
- **UP = 1 ne garantit pas un paiement réussi** : il prouve seulement que Prometheus a lu `/metrics` de Payment. Avec la base arrêtée, UP restait à 1 pendant que les paiements échouaient (503).
- **P95 vs moyenne** : le P95 montre ce que vivent les 5 % de clients les plus lents ; la moyenne masque les pics.
- **KPI pour le DG** : disponibilité, taux de succès, taux d'erreur, latence P95. **Réservés au NOC** : CPU, mémoire, état des cibles, débit détaillé.

## 7. Preuves : captures

**Dashboard Grafana (7 panneaux alimentés, période « Last 15 minutes »).** Capture prise vers 15:51, l'axe horizontal affiche 15:40 à 15:50.

![Dashboard Grafana AfriOps](captures/grafana_dashboard.png)

Lecture de la capture :

- **Collecte** : UP. **Succès sur 5 min** : 705. **Taux d'erreur** : 0 %.
- **Débit** : environ 4 req/s, avec un **creux à 0 entre 15:41 et 15:49 environ**. Ce creux n'est pas une panne : c'est l'intervalle pendant lequel le générateur de trafic de la session était arrêté, avant d'être relancé. Le CPU (≈ 8 % d'un cœur en charge, ≈ 0 % sans trafic) suit exactement la même forme.
- **Latence P95** : entre 50 et 65 ms, stable sous charge.
- **Mémoire** : **310 à 320 Mo**, avec une marche à la reprise du trafic. Le contrôle direct sur Prometheus donne 323 Mio pour le processus `payment` (308 Mio selon `docker stats`).

**Point d'attention sur la mémoire.** Cette valeur est **4 à 6 fois supérieure** à la base mesurée en début de session (55 à 73 Mio, section 2) et **dépasse le seuil Warning de 256 Mio** de la matrice (section 3) : l'alerte mémoire se déclencherait. Le processus `payment` tournait depuis environ 7 heures sans redémarrage, après des tests de charge jusqu'à 60 clients simultanés. La cause n'a **pas été étudiée** : mémoire simplement conservée après la charge, ou fuite progressive ? Il faudrait suivre la mémoire pendant une charge constante et après redémarrage pour trancher. En attendant, la valeur de 72,8 Mio de la section 2 doit se lire comme une mesure de début de session.

*Remarque d'unité : le panneau affiche « MB » alors que la requête divise par 1024 × 1024 ; l'unité exacte est le Mio.*

**Collecte Prometheus.** La page *Status > Target health* de Prometheus (`http://localhost:9090/targets`) montre le job `payment` : 1 cible sur 1 en état **UP**, endpoint `http://payment:8000/metrics`, dernier relevé 3 s avant la capture, durée 2 ms. C'est la condition préalable aux requêtes de la section 2.

![Prometheus : cible payment UP](captures/prometheus_targets.png)

*Limites de cette preuve : la capture ne montre pas l'heure du poste, et elle prouve seulement que la collecte fonctionne. Elle ne dit rien sur le résultat des paiements (voir la question « UP = 1 » de la section 6).*
