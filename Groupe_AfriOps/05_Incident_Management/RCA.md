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
| 3 | Superviser tous les services (cibles customer et wallet) ou une sonde de bout en bout (paiement de test toutes les 15 s) | Détection | SRE | J+7 — **sonde réalisée et testée** (voir ci-dessous), à brancher sur une alerte réelle |
| 4 | Faire vérifier ses dépendances par `/health` (ou ajouter `/ready`) | Préventive | DevOps | J+7 |
| 5 | Alerte `PaymentDown` et alerte sur taux d'erreur > 10 % (voir TP 2) | Détection | SRE | J+3 |
| 6 | Au moins 2 réplicas de customer et wallet derrière un répartiteur | Corrective | DevOps / architecte | J+30 |
| 7 | Runbook « paiement en échec » : diagnostic par `ps`, logs et test des dépendances | Organisationnelle | Lead | J+7 |

## Action 3 réalisée : sonde de paiement de bout en bout

L'action n°3 était restée une recommandation. Elle est maintenant implémentée et testée : [sonde_paiement.py](sonde_paiement.py) envoie un paiement de test (aucun argent réel), classe le résultat en **OK / SLOW / FAIL / DOWN**, émet une **ALERTE** après 2 mesures non OK consécutives et une **REPRISE** au premier OK. Elle ne dépend ni de Prometheus ni de Grafana : une panne de la supervision ne l'aveugle pas.

**Tests** : [test_sonde.py](test_sonde.py), 15 tests `pytest` (valeurs limites de la classification, suivi des échecs consécutifs, mesure contre un faux serveur, serveur absent). J'ai cassé le code volontairement à 5 endroits sur une copie : **les 5 erreurs font échouer un test**.

**Essai sur panne réelle** (customer arrêté pendant ≈ 29 s, une mesure toutes les 2 s) : chronologie dans `sonde_test_reel_chronologie.txt`, mesures brutes dans `sonde_journal_test_reel.jsonl`.

| Événement | Délai depuis l'arrêt de customer |
|---|---|
| **ALERTE** de la sonde | **+10,0 s** |
| Redémarrage de customer | +29 s |
| **REPRISE** constatée par la sonde | +31,5 s (≈ 2,5 s après le redémarrage) |

Les délais sont mesurés entre des horodatages pris autour des commandes `docker compose` : précision d'environ 1 s.

Sur 31 mesures : 23 OK et 8 FAIL (HTTP 503), aucune mesure DOWN ni SLOW.

**Comparaison avec la détection par alertes Prometheus** (TP 2, scénario wallet arrêté) : alerte `PaymentErrors` en Firing à **+40 s après la première erreur** avec l'intervalle d'évaluation réglé à 10 s, environ 90 s avec le réglage par défaut. Dans l'incident INC-001, elle n'était même pas passée en Firing à la réparation. **Réserve** : ces chiffres viennent de scénarios différents (customer ici, wallet au TP 2) ; l'ordre de grandeur (une dizaine de secondes contre plusieurs dizaines) est fiable, la différence exacte ne l'est pas.

**Ce que la mesure apprend en plus**

- **Un paiement en échec dure ≈ 3,9 s** (4 mesures : 4,02 / 3,86 / 3,84 / 3,89 s), car `payment` attend 4 s avant de renoncer. Le **délai de la sonde doit donc dépasser 4 s** (6 s ici), sinon elle verrait un délai dépassé (DOWN) au lieu d'un 503 (FAIL). Les mesures d'une panne sont lentes : avec un cycle de 2 s, la sonde enchaîne en réalité une mesure toutes les ≈ 6 s pendant la panne, ce qui borne la rapidité de détection.
- Le seuil « 2 échecs consécutifs » évite de réagir à un a-coup isolé, au prix d'**une mesure de retard** (≈ 6 s pendant une panne, vu la durée d'un échec). À ajuster selon le coût d'un faux positif.

**Limites** : la sonde est un script lancé à la main ; elle n'est **ni supervisée, ni branchée sur une notification** (aucun envoi de message), et elle teste un seul parcours (paiement 1). Elle ne remplace pas `PaymentDown` ni la supervision des dépendances (actions 2, 4 et 5). Un essai sur une seule panne, avec une dépendance.

**Reproduire** : `python sonde_paiement.py --intervalle 5` pour surveiller en continu ; `python -m pytest test_sonde.py` pour les tests.

## Enseignement principal
La panne a été **réparée plus vite qu'elle n'a été détectée par la supervision** : dans ce scénario, le seul signal fiable a été le signalement humain. Le point à corriger en priorité est la détection (actions 2, 3 et 5), avant la capacité.
