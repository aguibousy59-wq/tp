# TP 2 — Test des règles d'alerte supplémentaires

Groupe X · AfriOps AI · test du 19 décembre 2026, 13:10–13:18 (UTC)
Preuves : `02_test_regles_chronologie.txt` (journal horodaté), script `02_test_regles_supplementaires.sh`, règles `02_alerts_extra.yml`.

## 1. Objectif

Au TP 2, trois règles ont été proposées et validées par `promtool` sans avoir été vues en alerte active : `PaymentDown`, `PaymentLatencyP95High` et `PaymentErrorRateHigh`. Ce test vérifie qu'elles se déclenchent réellement, puis se résolvent.

## 2. Méthode

- **Prometheus jetable** (même image `prom/prometheus:v3.0.1`) qui charge `02_alerts_extra.yml` **sans modification** et scrute `payment:8000`. Le Prometheus du lab n'est pas touché ; le Prometheus jetable est supprimé à la fin.
- Il évalue les règles **toutes les 5 s** (au lieu de 60 s dans le lab). Le test vérifie donc la **logique** des règles et le respect de leurs durées `for`, mais **pas les délais réels du lab**, qui seraient plus longs d'une à deux minutes.
- **Panne A (`PaymentDown`)** : arrêt du conteneur `payment` (`docker compose stop payment`).
- **Panne B (latence)** : `wallet` est gelé avec `docker compose pause wallet`. `payment` attend alors le délai maximal de 4 s de son appel à `wallet` avant de répondre en 503 ; chaque paiement dure donc plus de 4 s. Trafic : `traffic.py`, un paiement toutes les ~5 s.

## 3. Résultats

| Règle | Condition | Durée `for` | Observé |
|---|---|---|---|
| `PaymentDown` | `up{job="payment"} == 0` | 30 s | `pending` à +6 s, **`firing` à +37 s** après l'arrêt. Résolue 7 s après le redémarrage de `payment` (paiement de nouveau en 200 à +4 s) |
| `PaymentLatencyP95High` | P95 sur 5 min > 1 s | 2 min | `pending` à +13 s, **`firing` à +130 s** (2 min après le début de `pending`). P95 mesuré ≈ 4,9 s. Résolue **296 s** après le dégel de `wallet` |
| `PaymentErrorRateHigh` | taux d'erreur > 10 % sur 1 min | 1 min | `pending` à +13 s, **`firing` à +71 s**. S'est éteinte environ 40 s après le dégel |
| `PaymentErrors` (règle d'origine) | une erreur dans la minute | 5 s | `pending` à +13 s, **`firing` à +16 s** (évaluation toutes les 5 s dans ce test) |

Les durées observées correspondent aux durées `for` écrites dans les règles : 30 s, 2 min et 1 min.

## 4. Ce que ce test apprend

- **`PaymentDown` marche et est rapide**, mais ne dit que « Prometheus ne lit plus Payment ». Pendant la panne B, `up` valait 1 tandis que les paiements échouaient : les deux alertes sont complémentaires.
- **La latence P95 reste en alerte longtemps après la réparation** : 296 s après le dégel, alors que le service répondait en 200 depuis la première seconde. Cause : la fenêtre de 5 min (`rate(...[5m])`) garde en mémoire les paiements lents. Une règle sur une fenêtre plus courte réagirait plus vite à la reprise mais serait plus nerveuse.
- **Le P95 de 4,87 s n'est pas une mesure exacte** : les paiements durent un peu plus de 4 s et tombent dans le seau d'histogramme (2,5 s – 5 s) ; Prometheus interpole à l'intérieur du seau. À lire comme « entre 2,5 et 5 s ».
- **Les trois alertes se déclenchent en même temps** quand une dépendance est bloquée : en vrai, il faudrait regrouper ou hiérarchiser les notifications pour ne pas noyer l'astreinte.
- **Aucune notification n'est configurée** : ces alertes n'étaient visibles que dans l'API Prometheus.

## 5. Limites

- Un seul essai par règle ; les durées sont des observations (pas de sondage de 3 s), pas une moyenne.
- Évaluation toutes les 5 s dans ce test. Avec `evaluation_interval: 1m` du lab, les délais seraient plus longs (voir `02_Alerting_PaymentErrors.md`).
- La latence élevée a été produite par un **blocage de `wallet`**, donc avec des paiements qui échouent en même temps. Une dégradation de latence avec des paiements réussis n'a pas été testée.
- `PaymentErrorRateHigh` ne se déclenche pas sans trafic (le dénominateur est filtré) : pas d'alerte, mais pas non plus de détection d'un trafic absent.
- Effet de bord sur le lab : `payment` a été redémarré, donc ses compteurs ont été remis à zéro (sans conséquence pour les données de la base).
