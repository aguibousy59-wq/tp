# Rapport d'incident INC-001

Laboratoire local, données fictives, aucun argent réel. Incident **simulé** : la panne a été injectée par l'opérateur (arrêt de `customer`), donc la cause était connue de celui qui a mené le diagnostic. Le MTTA et les durées ci-dessous sont **artificiellement courts** et ne représentent pas une équipe réelle. Chronologie brute : `chronologie_brute.txt`.

## Fiche incident

| Rubrique | Réponse / preuve |
|---|---|
| Incident ID | INC-001 |
| Début de la panne | 15:59:46 (arrêt de customer) |
| Heure de détection | 15:59:55 (signalement « paiements impossibles ») |
| Heure de prise en charge | 16:00:01 |
| Sévérité | **P1** : interruption totale du parcours de paiement |
| Impact technique | `POST /payment/1` → 503 ; `/health` → 200 (trompeur) ; customer `Exited (0)` ; wallet 200 ; Prometheus `payment = up` |
| Impact business | 100 % des paiements en échec pendant ≈ 29 s. À 150 000 transactions/jour (≈ 1,7 TPS en moyenne), environ 50 transactions auraient été touchées en conditions réelles. Aucune donnée perdue, aucun solde modifié |
| MTTA observé | **6 s** (détection → prise en charge) |
| Temps de restauration | **29 s** de l'arrêt à la reprise prouvée ; 8 s de la décision à la reprise |
| Cause racine | Service `customer` arrêté. Détail dans `RCA.md` |
| Action corrective | `docker compose start customer` (uniquement ce service) |
| Preuve de reprise | 3 paiements consécutifs = 200 à 16:00:12, 16:00:13, 16:00:14 ; collecte `up = 1` |
| Action préventive | Voir `RCA.md` |
| Responsable | Technology Lead (coordination), SRE (diagnostic), DevOps (exécution) |
| Deadline | À fixer par l'équipe (proposition : 7 jours) |

## Chronologie

| Heure | Événement |
|---|---|
| 15:59:46 | Panne : customer arrêté |
| 15:59:55 | T+0 détection (signalement client), ticket ouvert |
| 16:00:00 | `payment/1` = 503, `/health` = 200 |
| 16:00:01 | `docker compose ps` : customer `Exited (0) 14 seconds ago`, autres services sains. T+6 s : prise en charge |
| 16:00:01 | Logs payment : `status=error`, `503 Service Unavailable` répétés |
| 16:00:05 | Test des dépendances depuis payment : customer = `ConnectError`, wallet = 200 |
| 16:00:07 | Prometheus : payment up (donc pas une perte de visibilité) ; 6,3 erreurs sur 2 min |
| 16:00:07 | Hypothèse validée, plan de changement : action, risque faible, rollback = `stop`, contrôle = 3 paiements |
| 16:00:08 | Mitigation : `docker compose start customer` |
| 16:00:12-14 | Trois paiements = 200 |
| 16:00:15 | Reprise prouvée, `up = 1` |
| 16:01:29 | **L'alerte `PaymentErrors` passe en Firing, après la reprise** |

## Qualification : panne métier ou perte de visibilité ?
Panne **métier** : les paiements échouaient réellement. Prometheus et Grafana étaient sains, ce qui exclut une simple perte de visibilité.

## Hypothèses testées

| Hypothèse | Preuve | Test discriminant | Verdict |
|---|---|---|---|
| Base de données arrêtée | db `Up (healthy)` | `wallet/1` depuis payment → 200 | Rejetée |
| Wallet en panne | wallet `Up`, répond 200 | idem | Rejetée |
| **Customer arrêté** | `Exited (0)`, `ConnectError` | requête depuis payment | **Confirmée** |

## Communication DG

**À T+10 (point 1)**
> Incident INC-001 : les paiements sont interrompus depuis 15:59. Impact confirmé : 100 % des paiements en échec, aucune perte de données. Cause probable identifiée : un service interne (customer) est arrêté. Action en cours : redémarrage ciblé de ce service. Prochain point dans 10 minutes.

**À T+30 (résolution)**
> Incident INC-001 résolu. Les paiements fonctionnent à nouveau depuis 16:00:12, vérifié par trois paiements consécutifs. Durée de l'interruption : environ 30 secondes. Aucune perte de données. Une analyse de cause et un plan d'actions préventives suivent.

Aucune heure de reprise n'a été annoncée avant d'avoir la preuve.

## Limites de ce rapport
Un seul incident : ce n'est pas une moyenne statistique. Les durées sont celles d'une simulation locale : le MTTA et le temps de restauration réels dépendront de l'équipe, de l'heure et de la complexité de la panne.
