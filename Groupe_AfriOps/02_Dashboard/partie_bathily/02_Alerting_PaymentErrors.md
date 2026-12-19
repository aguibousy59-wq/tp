# TP 2 — Atelier 2B : alerting et qualité des métriques

Groupe X · AfriOps AI · test réalisé le 6 décembre 2026, 16:52–16:57 (UTC)
Preuves : `02_alerte_chronologie.txt` (journal horodaté + historique Prometheus), `02_test_alerte.sh` (script du test), `02_alerts_extra.yml` (règles proposées, non déployées).

## 1. La règle existante

Fichier `alerts.yml` du kit, validé par `promtool check rules` : **SUCCESS, 1 règle**.

| Élément | Valeur |
|---|---|
| Nom | `PaymentErrors` |
| Expression | `increase(afriops_requests_total{status="error"}[1m]) > 0` |
| Durée `for` | 5 s |
| Sévérité | warning |
| Notification externe | aucune (rien ne reçoit l'alerte, elle n'est visible que dans l'interface Prometheus) |

Point décisif : la configuration chargée par Prometheus indique `evaluation_interval: 1m`. La règle n'est donc évaluée **qu'une fois par minute**, malgré un `for` de 5 s. Pour passer de `pending` à `firing`, il faut deux évaluations consécutives, soit environ une minute d'écart.

## 2. Taux d'erreur et absence de données

Requête utilisée dans le dashboard :

```
100 * (sum(rate(afriops_requests_total{service="payment",status="error"}[1m])) or vector(0))
    / (sum(rate(afriops_requests_total{service="payment"}[1m])) > 0)
```

- Le numérateur absent vaut 0 (`or vector(0)`) : pas d'erreur n'est pas une absence de mesure.
- Le dénominateur nul est filtré (`> 0`) : sans trafic, **aucun taux n'est affiché**. Au repos, le panneau montre « N/A (pas de trafic) » et non 0 %.
- Constaté pendant le test : entre 16:56:00 et 16:56:30, le débit était nul et la série du taux d'erreur était **absente**, alors que le service était rétabli. Une série absente ne signifie pas zéro.

## 3. Test contrôlé (arrêt de wallet)

Protocole : arrêt de `wallet`, 2 × 60 paiements (`traffic.py`) pendant la panne, relance de `wallet`, suivi de l'alerte toutes les 5 s. État initial sain : alerte inactive, paiement 200.

| Heure | Événement | Temps depuis T0 |
|---|---|---|
| 16:52:52 | `wallet` arrêté (T0). Le paiement répond **503** | 0 s |
| 16:52:53 | Début du trafic : 120 paiements sur ≈ 2 min | +1 s |
| 16:53:28 | `PaymentErrors` observée en **pending** | +36 s |
| 16:54:24 | `PaymentErrors` observée en **firing** | +92 s |
| 16:54:59 | Fin du trafic : 120 réponses sur 120 en **503** ; compteur d'erreurs passé de 1 à 122 | +127 s |
| 16:54:59 | `wallet` relancé | — |
| 16:55:01 | Paiement de nouveau en **200** : reprise du service en **2 s** | — |
| 16:56:27 | Alerte de nouveau **inactive** | reprise + 88 s |

Mesures de Prometheus pendant la panne : taux d'erreur de 83 % à 100 % entre 16:53:00 et 16:55:00, débit stable à environ 0,96 req/s. La série `ALERTS` enregistrée par Prometheus confirme `pending` de 16:53:15 à 16:54:00, puis `firing` de 16:54:15 à 16:56:00 (pas de 15 s).

## 4. Analyse

- **Détection lente.** L'alerte passe en `pending` 36 s après la panne et en `firing` après 92 s, alors que le premier paiement a échoué en moins d'1 s. Cause : évaluation toutes les 60 s. Le sujet suggère d'observer `/alerts` « au moins 20 secondes » : ce n'est **pas suffisant** ici, il faut compter 1 à 2 minutes et maintenir des erreurs pendant ce temps.
- **Retour à la normale lent.** Le service est rétabli en 2 s, mais l'alerte reste active 88 s de plus. Cause : l'expression regarde les erreurs des 60 dernières secondes (fenêtre glissante) et n'est réévaluée qu'une fois par minute. L'alerte ne s'éteint que lorsque la dernière erreur est sortie de la fenêtre et que l'évaluation suivante a lieu.
- **Règle trop sensible.** Elle se déclenche dès qu'**une seule** erreur apparaît dans la minute, même sur une requête sans importance (par exemple un wallet inconnu comme `/payment/999`), et ne tient pas compte du trafic. Elle mélange la panne réelle et le bruit.
- **Alerte non reçue.** Aucun canal de notification n'est configuré : en vrai, personne ne serait prévenu.
- **Piste d'amélioration (non testée)** : ajouter `evaluation_interval: 5s` dans `prometheus.yml` pour réduire les délais, et déclencher sur un taux d'erreur plutôt que sur un compteur.

## 5. Alertes supplémentaires proposées

Règles écrites dans `02_alerts_extra.yml` (copie de `alerts.yml`), **validées par `promtool` (4 règles : SUCCESS), non déployées dans le Prometheus du lab**. Leur déclenchement a ensuite été testé sur un Prometheus jetable (évaluation toutes les 5 s) : les trois nouvelles règles ont atteint `firing` puis se sont résolues, voir `02_Test_regles_supplementaires.md`.

| Alerte | Condition | Durée | Criticité | Responsable | Runbook | Risque de faux positif |
|---|---|---|---|---|---|---|
| `PaymentDown` | `up{job="payment"} == 0` | 30 s | Critical | IT Ops / SRE | `docker compose ps -a`, logs de payment, test `POST /payment/1` | Redémarrage planifié ; ne dit pas que les paiements échouent (le contraire est vrai aussi : `up = 1` avec une base arrêtée) |
| `PaymentLatencyP95High` | P95 sur 5 min > 1 s | 2 min | Warning | IT Ops / SRE | `docker stats --no-stream`, contrôle de customer, wallet et db | Faible volume de requêtes : un percentile sur peu de points est instable |
| `PaymentErrorRateHigh` | taux d'erreur > 10 % sur 1 min | 1 min | Critical | Technology Lead (décision), SRE (diagnostic) | logs horodatés de payment, wallet et db ; ouvrir un incident | Pic isolé sur faible trafic ; **sans trafic, la série disparaît et aucune alerte ne part** : il faut une détection d'absence de trafic en complément |

## 6. Limites et ce qui reste à faire

- Un seul essai : les durées sont des observations (précision de ±5 s liée au pas de sondage), pas une moyenne statistique. Entre l'heure d'activation donnée par Prometheus (16:53:07) et ma première observation de `pending` (16:53:28), il y a un écart d'environ 20 s que je n'ai pas expliqué ; les horloges du Mac et des conteneurs sont pourtant à 2 s l'une de l'autre.
- Les règles supplémentaires ont été testées sur un Prometheus jetable qui évalue toutes les 5 s : leur logique et leurs durées `for` sont vérifiées, pas leurs délais réels dans le lab (évaluation toutes les 60 s).
- Il manque les **captures d'écran de l'interface Prometheus** (http://localhost:9090/alerts) montrant l'alerte active puis résolue : le journal et l'historique `ALERTS` en tiennent lieu, mais le sujet demande des captures. À prendre en relançant `02_test_alerte.sh` (environ 5 min) en gardant la page `/alerts` ouverte.

## Captures de la page /alerts de Prometheus (rejeu du 19 décembre 2026)

Le test a été rejoué avec une photographie de `http://localhost:9090/alerts` à chaque changement d'état : `02_captures_alertes/prometheus_alertes_1_inactive.png`, `..._2_pending.png`, `..._3_firing.png`, `..._4_resolved.png`. Journal : `02_captures_alertes/chronologie_captures.txt` ; script : `02_test_alerte_captures.sh` (avec `02_cap_alertes.py`).

Délais vus par l'API et la page : **Pending à +45 s, Firing à +106 s** après l'arrêt de wallet, retour à Inactive 156 s après son redémarrage (premier essai : +36 s, +92 s, 88 s). Les délais varient d'un essai à l'autre parce que l'évaluation se fait une fois par minute.

Écart de datation, expliqué par mesure : la page affiche « Active Since 41 s » et l'historique `ALERTS` date l'alerte de 14:45:07 (échantillons à xx:07,093 chaque minute), mais Prometheus n'exécute l'évaluation qu'à xx:47,295 (champ `lastEvaluation` de l'API), soit 40 s plus tard ; l'API montre donc les changements d'état à 14:45:47, 14:46:48 et 14:49:47. Les horloges concordent à 1 s près. Non établi : pourquoi cette phase de 40 s (elle était d'environ 21 s au premier essai) ; hypothèse non vérifiée : pause de la machine virtuelle Docker pendant la veille du Mac. Détail dans le rapport du groupe, §5 bis.
