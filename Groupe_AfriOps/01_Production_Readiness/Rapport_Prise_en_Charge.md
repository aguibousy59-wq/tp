# Rapport de prise en charge – AfriOps (TP 1)

Environnement : laboratoire local, données fictives, aucun argent réel.

## 1. Preuves relevées

| Contrôle | Résultat |
|---|---|
| `docker compose ps -a` | customer, wallet, payment, prometheus, grafana : Up (23 h). **db : Exited (0) depuis 3 h** |
| Ressources (`docker stats`) | payment 0,17 % CPU / 55 Mio ; wallet 0,26 % / 41 Mio ; customer 0,25 % / 44 Mio ; prometheus 23 Mio ; grafana 60 Mio |
| `/health` avec db arrêtée | HTTP 200 (**faux positif** : ne teste pas les dépendances) |
| `POST /payment/1` avec db arrêtée | **HTTP 503** (échec métier) |
| Prometheus targets | payment = UP |
| Grafana | `database: ok` |
| Après `docker compose start db` | db healthy en 7 s ; payment/1 et /2 = 200 ; payment/999 = 503 (wallet inconnu, attendu) ; wallet 1 = 100000 |

Conclusion clé : un health check positif ne prouve pas le succès métier. Seul le `POST /payment/1` révèle la panne.

## 2. Matrice de criticité

| Service | Statut | Criticité | Impact si arrêté |
|---|---|---|---|
| Customer | Up | Haute | Paiement impossible (503) |
| Wallet | Up | Haute | Paiement impossible (503) |
| Payment | Up | Critique | Point d'entrée : plus aucun paiement |
| PostgreSQL | Arrêtée puis restaurée | Critique (SPOF) | Wallet en erreur, donc paiement en échec |
| Prometheus | Up | Moyenne | Perte de visibilité et d'alertes, paiements non affectés |
| Grafana | Up | Faible | Perte de tableaux de bord seulement |

## 3. Risques

1. PostgreSQL est un point de défaillance unique, sans réplique.
2. `/health` ne reflète pas l'état des dépendances.
3. Pas de volume Grafana : les dashboards sont perdus à l'arrêt, d'où l'export JSON.
4. Aucune notification externe d'alerte.
5. Simulation sur un seul hôte, sans HA.

## 4. Décision

**No-Go initial** : la base était arrêtée, les paiements échouaient.
**Go après remédiation** : db redémarrée, trois paiements de contrôle conformes, collecte UP.

Conditions de maintien en Go : surveiller `PaymentErrors`, ajouter un contrôle de dépendances au health check, planifier une réplique de la base.

Responsable : Technology Lead · IT Ops / SRE pour la surveillance.
