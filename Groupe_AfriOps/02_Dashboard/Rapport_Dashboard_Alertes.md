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
| `PaymentErrorRateHigh` | taux d'erreur > 10 %, diviseur non nul | 20 s | Critique | `promtool` OK ; **Firing observé** (+50 s au §5 ; +28 s au §5 bis d) |
| `PaymentDown` | `up{job="payment"} == 0` | 30 s | Critique | `promtool` OK ; **Firing observé** (+35 s après l'arrêt de payment, version exacte, §5 bis d) |
| `PaymentLatencyP95High` | P95 > 1 s sur 2 min | 1 min | Warning | `promtool` OK ; Pending observé au §5. **Firing observé** à +69 s avec la version exacte (§5 bis d), et à +130 s avec une variante (fenêtre 5 min, `for: 2m`, §5 bis b) |

Responsable proposé : SRE pour les trois, avec le Lead en escalade pour `PaymentErrorRateHigh`. Faux positifs possibles : redémarrage planifié (`PaymentDown`), faible trafic (taux d'erreur et P95 calculés sur très peu de requêtes). Chaque règle porte une annotation `runbook` avec les commandes de diagnostic.

**Reste à faire** : décider d'adopter ou non ces règles dans le kit ; tester une lenteur **sans** erreurs (les essais du §5 bis provoquent la latence en gelant wallet, donc avec des erreurs). `PaymentDown` et la règle de latence ont été vues en Firing avec leur version exacte (§5 bis d).

## 5 bis. Test complémentaire en alerte active (Bathily, 19 décembre 2026)

Deuxième série d'essais, faite séparément sur le même laboratoire, qui complète le §4 et le §5. Rapports détaillés et journaux bruts : [partie_bathily/](partie_bathily/) (`02_Alerting_PaymentErrors.md`, `02_Test_regles_supplementaires.md`, `02_alerte_chronologie.txt`, `02_test_regles_chronologie.txt`, règles `02_alerts_extra.yml`).

**a) Test contrôlé de `PaymentErrors` sur le Prometheus du kit** (évaluation toutes les minutes, wallet arrêté, trafic continu pendant 2 min).

| Événement | Délai après l'arrêt de wallet |
|---|---|
| `PaymentErrors` → Pending | +36 s |
| `PaymentErrors` → Firing | **+92 s** |
| Retour à la normale | 88 s après le redémarrage de wallet |

Ce second essai confirme l'ordre de grandeur du §4 (≈ 90 s) et sa cause : l'`evaluation_interval` de 1 minute par défaut, et non le `for: 5s`. Les deux essais ne sont pas identiques (volume d'erreurs et moment du cycle d'évaluation différents), d'où un Pending à +36 s ici contre ≈ 90 s au §4 : le délai dépend de la phase du cycle d'une minute.

**b) Les règles supplémentaires vues en Firing**, sur un Prometheus **jetable** évaluant toutes les 5 s (le Prometheus du kit n'est pas modifié). Ce test vérifie la logique des règles et leurs durées `for`, pas les délais réels du laboratoire.

| Règle | Panne provoquée | Durée `for` | Résultat observé | Retour à la normale |
|---|---|---|---|---|
| `PaymentDown` | `docker compose stop payment` | 30 s | Pending à +6 s, **Firing à +37 s** | 7 s après le redémarrage |
| `PaymentLatencyP95High` | `docker pause wallet` (chaque paiement attend 4 s) | 2 min | Pending à +13 s, **Firing à +130 s**, P95 ≈ 4,9 s | **296 s** après le dégel |
| `PaymentErrorRateHigh` | idem | 1 min | Pending à +13 s, **Firing à +71 s** | ≈ 40 s après le dégel |
| `PaymentErrors` (kit) | idem | 5 s | Pending à +13 s, Firing à +16 s | ≈ 56 s après le dégel |

**c) Captures de la page `/alerts` du Prometheus du kit** (`http://localhost:9090/alerts`). Le test a) a été rejoué le 19 décembre à 14:44–14:50 UTC, avec la page photographiée à chaque changement d'état vu par l'API. Script : `partie_bathily/02_test_alerte_captures.sh`, journal : `partie_bathily/02_captures_alertes/chronologie_captures.txt`.

**Capture 1 : Pending** (14:45:53). Le badge orange « PENDING (1) » apparaît sur le groupe `afriops` et sur la règle ; la ligne d'alerte indique « Active Since » 41 s et la valeur de l'expression (2,18).

![Prometheus /alerts : PaymentErrors en Pending](captures/prometheus_alertes_2_pending.png)

**Capture 2 : Firing** (14:46:54). Badge rouge « FIRING (1) », « Active Since » 1 min 42 s, valeur 56,7 erreurs sur la minute.

![Prometheus /alerts : PaymentErrors en Firing](captures/prometheus_alertes_3_firing.png)

**Captures 3 et 4 : avant la panne (14:44:59) et retour à Inactive (14:49:56).** Même écran, badge vert « INACTIVE (1) » : l'état initial et l'état final sont identiques.

<table>
<tr>
<td><img src="captures/prometheus_alertes_1_inactive.png"></td>
<td><img src="captures/prometheus_alertes_4_resolved.png"></td>
</tr>
</table>

| Événement (rejeu) | Délai |
|---|---|
| `PaymentErrors` visible en Pending | +45 s après l'arrêt de wallet |
| `PaymentErrors` visible en Firing | **+106 s** |
| Paiement de nouveau en 200 | 3 s après le redémarrage de wallet |
| Retour à Inactive | 156 s après le redémarrage |

Le rejeu donne +45 s et +106 s, contre +36 s et +92 s au premier essai (a) : le Pending et le Firing tombent sur le cycle d'évaluation d'une minute, donc le délai varie d'une tentative à l'autre. 120 paiements en 503 pendant la panne. Le service `payment` n'a pas été redémarré cette fois.

**Écart de datation : expliqué par mesure.** Sur la capture 2, « Active Since » vaut 41 s et l'historique `ALERTS` contient des échantillons à 14:45:07,093 (puis 14:46:07, 14:47:07, 14:48:07) : l'alerte est **datée** de 14:45:07. Pourtant l'API ne l'a montrée à mon script qu'à 14:45:47. La raison est que Prometheus distingue deux instants : l'**horodatage d'évaluation**, aligné sur une grille (ici la seconde 07,093 de chaque minute) et repris par `Active Since` et par la série `ALERTS`, et l'**instant où l'évaluation s'exécute réellement**, ici la seconde 47,295 de chaque minute (champ `lastEvaluation` de `/api/v1/rules`, relevé à 14:56:47,295). Les changements d'état visibles par l'API tombent sur les exécutions : 14:45:47 (Pending), 14:46:48 (Firing), 14:49:47 (retour à Inactive). L'écart est de 40 s (47,295 − 07,093). Les horloges du Mac et des conteneurs concordent à 1 s près : ce n'est pas un défaut d'horloge.

Ce que cela change : une alerte « datée » 14:45:07 n'est visible qu'à 14:45:47, et le délai de détection vu par l'opérateur contient ces 40 s en plus de l'intervalle d'une minute. Les délais du tableau ci-dessus sont ceux **vus par l'opérateur**. **Non établi** : pourquoi les deux instants sont décalés de 40 s ; au premier essai (6 décembre), l'alerte était datée xx:07 mais l'API l'avait montrée seulement 21 s plus tard, donc la phase d'exécution était différente ce jour-là. Hypothèse non vérifiée : la phase d'exécution a changé depuis (par exemple pendant une pause de la machine virtuelle Docker à la mise en veille du Mac).

**d) Version exacte d'`alerts_proposees.yml`** (fichier non modifié, évalué toutes les 10 s comme l'impose son `interval: 10s`, Prometheus jetable, 19 décembre 14:58–15:03 UTC). Script : `partie_bathily/02_test_regles_proposees_exactes.sh` ; journal : `partie_bathily/02_regles_proposees_exactes_chronologie.txt`.

| Règle | Panne provoquée | Résultat observé | Retour à la normale |
|---|---|---|---|
| `PaymentDown` (`for: 30s`) | `docker compose stop payment` | Pending à +5 s, **Firing à +35 s** | 10 s après le redémarrage de payment |
| `PaymentErrors` (kit, évaluée à 10 s) | `docker pause wallet` | **Firing à +19 s** | éteinte ≈ 60 s après le dégel |
| `PaymentErrorRateHigh` (`for: 20s`) | idem | Pending à +10 s, **Firing à +28 s** | éteinte ≈ 41 s après le dégel |
| `PaymentLatencyP95High` (`[2m]`, `for: 1m`) | idem | Pending à +10 s, **Firing à +69 s**, P95 ≈ 4,9 s | **121 s** après le dégel |

Les quatre règles du fichier se déclenchent donc avec leurs paramètres d'origine. La règle de latence se résout en 121 s avec sa fenêtre de 2 min, contre 296 s avec la fenêtre de 5 min de la variante du b) : la fenêtre plus courte pardonne plus vite. Limites : un seul essai ; évaluation toutes les 10 s sur un Prometheus jetable (pas les 60 s du kit, voir plus haut) ; latence provoquée par un gel de wallet, donc avec des erreurs simultanées.

**Lecture honnête**

- **Variantes, pas les règles de ce fichier.** Ce test a chargé le fichier `partie_bathily/02_alerts_extra.yml`. `PaymentDown` y est **identique** à celle d'`alerts_proposees.yml`. `PaymentLatencyP95High` y utilise une fenêtre de 5 min et `for: 2m` (ici `[2m]` et `for: 1m`), et `PaymentErrorRateHigh` y utilise `for: 1m` (ici `for: 20s`). Le test b) prouve donc la logique ; les paramètres exacts de ce fichier sont vérifiés au d).
- **La latence reste en alerte longtemps après la réparation** : 296 s, alors que le service répondait en 200 dès la première seconde, parce que la fenêtre de 5 min garde les paiements lents en mémoire. Une fenêtre de 2 min, comme dans ce fichier, réagirait plus vite à la reprise mais serait plus nerveuse.
- **Le P95 de 4,87 s n'est pas une mesure exacte** : les paiements durent un peu plus de 4 s et tombent dans la tranche d'histogramme 2,5 à 5 s, que Prometheus interpole. À lire comme « entre 2,5 et 5 s ».
- **`PaymentDown` et `PaymentErrors` sont complémentaires** : pendant la panne de wallet, `up` valait 1 pendant que les paiements échouaient.
- **Les trois alertes se déclenchent ensemble** quand une dépendance est bloquée. Sans regroupement des notifications, l'astreinte serait noyée. Aucune notification n'est configurée dans le kit : les alertes ne sont visibles que dans Prometheus.
- **Limites** : un seul essai par règle et par configuration ; la latence a été provoquée par un blocage de wallet, donc avec des erreurs simultanées (une lenteur avec des paiements réussis n'a pas été testée) ; la page `/alerts` n'est capturée que pour `PaymentErrors` (règle du kit) : les trois règles supplémentaires, testées sur un Prometheus jetable supprimé ensuite, n'ont que le journal horodaté. Après le test b), le service `payment` a été redémarré, ce qui a remis ses compteurs à zéro.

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

**Correction des tuiles « sans données » (19 décembre).** Sans trafic, la tuile « Taux d erreur (%) » affichait « No data » en **vert**, comme si tout allait bien. La cause : la couleur de base du seuil (vert) s'appliquait aussi quand il n'y avait aucune valeur. Le dashboard de la partie Bathily avait le même défaut sur deux tuiles (« N/A (pas de trafic) » en vert). Correction dans `AfriOps_Dashboard.json` : couleur de base **grise**, vert à partir de 0, orange à 5, rouge à 10. Les mêmes seuils sont corrigés dans `partie_bathily/02_Dashboard_Grafana.json` et `02_Dashboard_Grafana_import.json`.

Avant (sans trafic) : « No data » vert.

![Avant : No data en vert](captures/dashboard_sans_donnees_avant.png)

Après (sans trafic) : « No data » gris.

![Après : No data en gris](captures/dashboard_sans_donnees_apres.png)

Après (avec trafic) : 0 % reste vert.

![Après avec trafic : 0 % en vert](captures/dashboard_avec_trafic_apres.png)

Vérification faite sur un Grafana jetable (accès anonyme local, sans mot de passe), d'abord relié à un Prometheus vide, puis au laboratoire avec trafic ; les captures du dashboard de Bathily sont dans `partie_bathily/02_captures_dashboard/`. « Payment scrape (UP) » et « Succes sur 5 min » restent **rouges** sans données : c'est voulu, une collecte absente est un problème. Le fichier n'a pas pu être réimporté dans le Grafana du groupe (identifiants administrateur inconnus de moi) : réimporter `AfriOps_Dashboard.json` pour que le changement apparaisse dans leur Grafana.
