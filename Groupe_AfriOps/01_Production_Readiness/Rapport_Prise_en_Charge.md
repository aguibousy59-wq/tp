# TP 1 – Production Readiness : rapport de prise en charge

**AfriOps AI** – laboratoire local, données fictives, aucun argent réel ne circule.
**Objet** : accepter ou refuser le transfert de responsabilité de la plateforme de paiement.
**Recette** : 14/12/2026, 11:41 à 11:43 (heure du poste, UTC). Docker 29.9.3, moteur linux/x86_64, archive AMD64.

| Rôle | Responsabilité dans la recette |
|---|---|
| Technology Lead | Coordination, validation des preuves, décision Go/No-Go |
| IT Ops / SRE | Exécution des tests, diagnostic, contrôle de reprise |
| DevOps | Démarrage de la stack, arrêts et redémarrages contrôlés |
| Data & AI | Lecture des métriques Prometheus, ressources, compteurs |

Fichiers de preuves joints :
- [preuves_recette_20261214.txt](preuves_recette_20261214.txt) : périmètre, état des conteneurs, ressources, parcours métier, dépendances, monitoring et logs.
- [preuves_dependances_20261214.txt](preuves_dependances_20261214.txt) : arrêt d'un seul service à la fois, impact constaté et délai de reprise.
- [preuves_avant.txt](preuves_avant.txt) / [preuves_apres.txt](preuves_apres.txt) : première prise en main du 06/12. La base était alors arrêtée.

---

## 1. Périmètre

Chaîne métier : **Client → Payment (8000) → Customer puis Wallet → PostgreSQL**. Prometheus (9090) collecte `/metrics` de Payment toutes les 5 s, et Grafana (3000) interroge Prometheus.

| Service | Image | Port publié | Rôle |
|---|---|---|---|
| payment | afriops-lab:1.0 | 127.0.0.1:8000 | Point d'entrée, orchestre l'appel à Customer puis à Wallet |
| customer | afriops-lab:1.0 | aucun (réseau Docker) | Vérifie que le client est actif |
| wallet | afriops-lab:1.0 | aucun (réseau Docker) | Lit le solde dans PostgreSQL |
| db | postgres:16 | aucun (réseau Docker) | Stocke les wallets (volume `dbdata`) |
| prometheus | prom/prometheus:v3.0.1 | 127.0.0.1:9090 | Collecte des métriques, règle `PaymentErrors` |
| grafana | grafana/grafana:11.4.0 | 127.0.0.1:3000 | Visualisation |

Les ports sont publiés uniquement sur 127.0.0.1. Customer, Wallet et la base ne sont pas exposés.

## 2. Inspection des conteneurs

| Service | État | CPU | Mémoire | Erreurs dans les logs |
|---|---|---|---|---|
| customer | Up | 0,29 % | 56,6 Mio | Aucune |
| wallet | Up | 0,32 % | 38,0 Mio | 404 sur `/wallet/999` (attendu : wallet inconnu) |
| payment | Up | 0,64 % | 40,0 Mio | `payment id=999 status=error` (attendu) |
| db | Up (healthy) | 0,04 % | 34,5 Mio | **« database system was not properly shut down; automatic recovery in progress »** |
| prometheus | Up | 0,22 % | 77,4 Mio | Aucune |
| grafana | Up | 0,09 % | 66,4 Mio | « database is locked » au démarrage, sans conséquence |

Les ressources sont très faibles (moins de 1 % de CPU, environ 313 Mio au total sur 7,6 Gio). Le laboratoire est au repos, ces valeurs ne représentent pas la charge cible de 40 TPS.

**Point d'attention** : PostgreSQL a démarré après un arrêt brutal (dernier état propre : 06/12 à 12:39 UTC). La récupération automatique a réussi et les données sont intactes, mais un arrêt brutal de la base n'est pas acceptable en production.

## 3. Checklist de recette (Atelier 1A)

| # | Test | Attendu | Obtenu | Statut | Responsable |
|---|---|---|---|---|---|
| T1 | `docker compose ps -a` | 6 services Up, db healthy | 6 Up, db healthy | ✅ OK | DevOps |
| T2 | `GET /health` | 200, `status: up` | 200 `{"service":"payment","status":"up"}` | ✅ OK | SRE |
| T3 | `POST /payment/1` | 200, `simulated_success` | 200 `simulated_success`, « No money moved » | ✅ OK | SRE |
| T4 | `POST /payment/2` | 200, `simulated_success` | 200 `simulated_success` | ✅ OK | SRE |
| T5 | `POST /payment/999` (wallet inconnu) | 503 | 503 `Dependency failure` (Wallet 404) | ✅ OK | SRE |
| T6 | Payment → `customer/1` | Client actif | `{'id': 1, 'active': True}` | ✅ OK | DevOps |
| T7 | Payment → `wallet/1` | Solde 100000 | `{'id': 1, 'balance': 100000}` | ✅ OK | DevOps |
| T8 | `SELECT * FROM wallets` | 2 lignes, soldes inchangés | (1, 100000), (2, 50000), somme 150000 | ✅ OK | Data & AI |
| T9 | Prometheus targets | payment UP | `payment up http://payment:8000/metrics` | ✅ OK | Data & AI |
| T10 | Règle d'alerte chargée | `PaymentErrors` présente | `PaymentErrors` inactive, puis *pending* pendant les pannes | ✅ OK | Data & AI |
| T11 | Grafana `/api/health` | `database: ok` | `database: ok`, v11.4.0 | ✅ OK | Data & AI |
| T12 | Soldes après paiements | Aucun solde modifié | Somme toujours 150000 | ✅ OK | Lead |
| T13 | Contrôle `customer/999` | Client inconnu refusé | **200 `active: True`** : le service accepte n'importe quel id | ⚠️ Écart | SRE |

Pour T13, le code de `customer` renvoie toujours `active: True` (stub). Le refus du paiement 999 vient seulement de Wallet. Le contrôle client n'est donc pas réellement effectué.

## 4. Tests d'impact : arrêt d'un service à la fois

Méthode : on arrête un seul service, on teste le paiement et `/health`, on redémarre, puis on vérifie la reprise avant de passer au service suivant.

| Service arrêté | Paiement | `/health` | Impact | Reprise après `start` |
|---|---|---|---|---|
| Grafana | ✅ 200 | 200 | Perte des tableaux de bord seulement | 1,9 s |
| Prometheus | ✅ 200 | 200 | Perte de collecte et d'alerting, paiement non affecté | 2,3 s |
| Customer | ❌ 503 (réponse en environ 8 s) | **200** | Plus aucun paiement | 2,1 s |
| Wallet | ❌ 503 (réponse en environ 8 s) | **200** | Plus aucun paiement | 2,2 s |
| PostgreSQL | ❌ 503 (réponse en environ 8 s) | **200** | Wallet en erreur, donc plus aucun paiement | 1,3 s, puis healthy en environ 15 s |

Après les tests : 3 paiements de contrôle à 200, db healthy, 2 wallets avec une somme de 150000.
Compteurs Prometheus : 14 succès et 9 erreurs (les erreurs correspondent aux tests volontaires).

**Constat principal** : `/health` reste à 200 dans les trois pannes métier. Un health check positif ne prouve pas que les paiements fonctionnent : seul le test `POST /payment` détecte la panne. Les échecs mettent aussi environ 8 s à revenir, car Payment attend jusqu'à 4 s de timeout sur chaque dépendance avant de répondre 503.

## 5. Matrice de criticité

| Service | Statut | Criticité | Impact si arrêté | Dépendances |
|---|---|---|---|---|
| Customer | Up | **Haute** | Paiement impossible (503, prouvé) | Aucune (stub sans base) |
| Wallet | Up | **Critique** | Paiement impossible (503, prouvé) | PostgreSQL |
| Payment | Up | **Critique** | Point d'entrée unique : plus aucun paiement, plus de métriques (`up = 0`) | Customer, Wallet |
| PostgreSQL | Up (healthy), récupération après arrêt brutal | **Critique (SPOF)** | Wallet répond 503, donc paiement impossible (prouvé) | Volume `dbdata` |
| Prometheus | Up | Moyenne | Paiement OK, mais aucune collecte ni alerte : incident invisible | Payment `/metrics` |
| Grafana | Up | Faible | Paiement OK, plus de visualisation, dashboards non persistés | Prometheus |

**Les trois dépendances critiques du parcours métier** sont Wallet, PostgreSQL et Customer. Chacune est un point unique, sans redondance.

## 6. Risques

| # | Risque | Probabilité | Impact | Responsable | Mesure proposée |
|---|---|---|---|---|---|
| R1 | PostgreSQL est un SPOF (1 instance, 1 volume, pas de réplique ni de sauvegarde planifiée) | Moyenne | Critique | SRE | Sauvegarde planifiée et testée (TP 4), réplique standby |
| R2 | `/health` ne teste pas les dépendances (faux positif prouvé 3 fois) | Élevée | Haute | DevOps | Ajouter un endpoint `/ready` qui vérifie Customer, Wallet et la base, plus une sonde synthétique `POST /payment` |
| R3 | Arrêt brutal de la base détecté au démarrage | Moyenne | Haute | DevOps | Toujours arrêter avec `docker compose stop` ou `down`, jamais `kill` ni fermeture forcée de Docker |
| R4 | Le service Customer accepte tout id (contrôle client inexistant) | Élevée | Haute (métier) | Lead / équipe dev | Brancher Customer sur une vraie source de clients, avec un test négatif dans la recette |
| R5 | Timeouts de 4 s par dépendance : environ 8 s avant un 503, risque de saturation sous charge | Moyenne | Moyenne | DevOps | Timeouts plus courts, circuit breaker, mesures au TP 3 |
| R6 | Seul Payment est supervisé, et `PaymentErrors` n'a aucune notification externe | Élevée | Moyenne | Data & AI | Ajouter des cibles et un Alertmanager, ainsi que les alertes PaymentDown, P95 et taux d'erreur (TP 2) |
| R7 | Grafana n'a pas de volume persistant | Élevée | Faible | Data & AI | Exporter le dashboard en JSON (TP 2) ou ajouter un volume |
| R8 | Tout tourne sur un seul hôte, sans HA ni site de secours | Certaine (labo) | Critique en production | Lead | Architecture DR (TP 4) |

## 7. Décision Go / No-Go

| Date | Décision | Motif |
|---|---|---|
| 06/12/2026 | **No-Go** | Base arrêtée, `POST /payment/1` en 503 alors que `/health` répondait 200 |
| 14/12/2026 | **Go conditionnel** | Les 12 tests fonctionnels sont conformes, chaque dépendance a été testée en panne et reprend en moins de 3 s, les données sont intactes et la collecte est UP |

**Décision : Go conditionnel pour l'exploitation du laboratoire.**
La plateforme rend le service métier attendu et sa reprise est maîtrisée. Ce n'est **pas** un Go pour une production réelle à 1 million de clients et 99,95 % de SLA : les risques R1, R2, R4 et R8 ne permettent pas de respecter le RTO de 30 min et le RPO de 5 min.

Conditions de maintien du Go :
1. Lancer un `POST /payment/1` de contrôle à chaque prise de poste, en plus de `/health` (SRE).
2. Surveiller l'alerte `PaymentErrors` et la cible `up{job="payment"}` en continu (Data & AI).
3. Ne jamais arrêter la base brutalement, et ne jamais utiliser `down -v` sans autorisation (DevOps).
4. Produire une sauvegarde de la base et la restaurer pour test avant le TP 4 (SRE).

Conditions de passage en No-Go : un paiement de contrôle en échec plus de 5 min, la base non healthy, ou des données incohérentes (nombre de lignes ou somme des soldes). Pour reprendre, il faudra un diagnostic, le redémarrage du seul service fautif, puis 3 paiements conformes.

**Validé par** : Technology Lead · **Surveillance** : IT Ops / SRE.
