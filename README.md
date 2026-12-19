# AfriOps AI : Production Operations & Crisis Management

Travaux pratiques jour 2, Master 2 Management Opérationnel. Plateforme de paiement **fictive** (clients, portefeuilles, paiements) exploitée comme en production : supervision, charge, sauvegarde et reprise, incident, ML, AIOps, comité de direction.

> **Dossier à lire en premier : [`Groupe_AfriOps/Groupe_AfriOps_Dossier_Final.pdf`](Groupe_AfriOps/Groupe_AfriOps_Dossier_Final.pdf)** (50 pages : sommaire, TP 1 à 8, signets).

## Livrables par TP (dossier `Groupe_AfriOps/`)

| TP | Dossier | Ce qu'il contient | Résultat clé (mesuré sur le laboratoire local) |
|---|---|---|---|
| 1 | `01_Production_Readiness` | Rapport de prise en charge, preuves, Go/No-Go | Version de l'équipe |
| 2 | `02_Dashboard` | Dashboard Grafana (JSON), requêtes, seuils, règles d'alerte testées | Détection d'une panne : alerte active ≈ 40 s après la première erreur (contre ≈ 90 s avec la configuration d'origine) |
| 3 | `03_Performance` | Test de charge par paliers, graphiques, rapport | Capacité ≈ 120 req/s, P95 de 35 ms à faible charge et 820 ms à saturation |
| 4 | `04_Backup_Restore` | Sauvegarde/restauration mesurée, schéma DR | 3 millions de lignes restaurées en ≈ 9 s, contenu identique (md5) |
| 5 | `05_Incident_Management` | Chronologie, rapport d'incident, RCA, sonde de détection | Panne détectée en ≈ 10 s par la sonde, 5/5 variantes de test détectées |
| 6 | `06_Machine_Learning` | Contrat de données, contrôle de dérive, tests | Fausses alertes de dérive réduites de 94 % à 1,9 % |
| 7 | `07_AIOps` | Collecte, moteur de décision, référence statistique, journal d'audit | 84 tests, validation sur le laboratoire réel |
| 8 | racine du dossier | Présentation au comité de direction (pptx + pdf) et plan | 6 diapositives, chiffres issus des TP 2 à 7 |

## Lire ces résultats avec prudence

- Tout est mesuré sur **une seule machine** (générateur de charge compris), avec des **données synthétiques** et un paiement simulé. Aucun argent réel.
- Les cibles métier (40 TPS, SLA 99,95 %, RTO 30 min, RPO 5 min) sont des **hypothèses du scénario**, pas des performances mesurées.
- Limites connues et non résolues (détaillées dans les rapports) : un blocage d'environ 16 s observé une fois pendant le test de charge, jamais reproduit ni expliqué ; la règle `PaymentDown` a été vue en alerte active (TP 2, §5 bis), mais la règle de latence P95 seulement dans une variante (fenêtre 5 min, `for: 2m`), pas dans la version exacte d'`alerts_proposees.yml` ; la référence du TP 7 vient d'une seule session de 38 relevés.
- Le dashboard Grafana doit être **importé à la main** (`Dashboards > New > Import`), avec la source Prometheus `http://prometheus:9090`.

## Rejouer les tests

```
docker compose up -d --no-build --pull never      # laboratoire
pip install -r requirements.txt pytest\npytest -q                                         # tous les tests, comme la CI
```

La CI GitHub (`.github/workflows`) exécute les tests à chaque envoi sur `main`.

---

## Kit de laboratoire (fourni)

Synthetic data only. No financial transaction is executed. Do not expose ports publicly. Demo credentials are local only.

From this folder: `docker compose up -d --build`, `docker compose ps`. Open http://localhost:8000/docs and POST /payment/1. Prometheus http://localhost:9090; Grafana http://localhost:3000 (default admin/admin, change locally). Add Prometheus datasource URL http://prometheus:9090.

Run traffic in another terminal: `python traffic.py` (Windows: `py traffic.py`). Stop db: `docker compose stop db`; observe failures; restore `docker compose start db`. Run `docker compose logs payment wallet`. AI: `docker compose run --rm payment python aiops.py` (outputs in ephemeral container; use local Python if files needed). Stop with `docker compose down` (keeps data). Never use -v unless intentionally resetting data.

This is a single-host simulation, not production HA. Nginx, Loki, MLflow, Kubernetes and true multisite failover are conceptual extensions, not bundled. Docker runtime testing required before class.