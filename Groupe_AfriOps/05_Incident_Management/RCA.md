# RCA : INC-001 (méthode des 5 pourquoi)

Analyse sans mise en cause d'une personne. Incident simulé : la cause immédiate a été injectée volontairement.

## Les 5 pourquoi
1. **Pourquoi les paiements échouaient-ils ?** Payment renvoyait 503 : l'appel à customer échouait (`ConnectError`).
2. **Pourquoi l'appel échouait-il ?** Le conteneur customer était arrêté (`Exited (0)`).
3. **Pourquoi personne n'a-t-il été alerté avant les clients ?** L'alerte `PaymentErrors` n'est passée en Firing qu'à 16:01:29, **après** la reprise (16:00:12). Elle est évaluée une fois par minute et exige deux évaluations.
4. **Pourquoi l'état « sain » était-il affiché ?** `/health` ne vérifie pas les dépendances (il renvoyait 200), et Prometheus ne surveille que payment (`up = 1`).
5. **Pourquoi cette lacune de conception ?** La supervision a été pensée par service, sans contrôle de bout en bout du parcours de paiement ni surveillance de customer et wallet.

## Causes

| Type | Cause |
|---|---|
| Cause immédiate | Service customer arrêté |
| Cause systémique | Pas de redondance de customer (point de défaillance unique) ; pas de redémarrage automatique (`restart:` absent de `compose.yaml`) |
| Facteurs aggravants | `/health` superficiel ; alerte évaluée toutes les minutes (`evaluation_interval` absent) ; détection par les clients, pas par la supervision ; aucune sonde ne teste le paiement complet |

## Ce qui a bien fonctionné
- Les logs (`status=error`, 503) et `docker compose ps` ont permis de localiser la cause en moins de 10 s.
- Un test depuis payment a départagé les hypothèses (customer en `ConnectError`, wallet en 200).
- La reprise a été ciblée : un seul service redémarré, aucun redémarrage global.

## Plan d'actions

| # | Action | Type | Responsable | Échéance proposée |
|---|---|---|---|---|
| 1 | Ajouter `restart: unless-stopped` aux services dans `compose.yaml` | Préventive | DevOps | J+3 |
| 2 | Régler `evaluation_interval: 10s` dans `prometheus.yml` | Détection | SRE | J+1 |
| 3 | Superviser tous les services (cibles customer et wallet) ou une sonde de bout en bout (paiement de test toutes les 15 s) | Détection | SRE | J+7 |
| 4 | Faire vérifier ses dépendances par `/health` (ou ajouter `/ready`) | Préventive | DevOps | J+7 |
| 5 | Alerte `PaymentDown` et alerte sur taux d'erreur > 10 % (voir TP 2) | Détection | SRE | J+3 |
| 6 | Au moins 2 réplicas de customer et wallet derrière un répartiteur | Corrective | DevOps / architecte | J+30 |
| 7 | Runbook « paiement en échec » : diagnostic par `ps`, logs et test des dépendances | Organisationnelle | Lead | J+7 |

## Enseignement principal
La panne a été **réparée plus vite qu'elle n'a été détectée par la supervision** : dans ce scénario, le seul signal fiable a été le signalement humain. Le point à corriger en priorité est la détection (actions 2, 3 et 5), avant la capacité.
