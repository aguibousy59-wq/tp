# TP 4 – Backup et Disaster Recovery

Laboratoire local, données fictives. La base `afriops` n'a jamais été modifiée ni supprimée : toutes les restaurations ont eu lieu dans des bases distinctes.

## 1. Sauvegarde et restauration (mesures)

| Étape | Résultat |
|---|---|
| Données source | wallet 1 = 100000, wallet 2 = 50000 (2 lignes, somme 150000) |
| `pg_dump` | 0,65 s, fichier `backup.sql` de 1 276 octets, copié sur l'hôte |
| Restauration dans `afriops_restore` | **0,5 s**, sans erreur (`ON_ERROR_STOP=1`) |
| Comparaison | 2 lignes, somme 150000 ; empreinte md5 du contenu **identique** (045312…c9d) |

Preuves : `backup.sql`, `preuves_restauration.txt`.

## 2. Atelier 4A : démonstration de la perte de données (RPO)

1. Restauration dans `afriops_dr_test`, puis écriture du wallet 999 (12 345) à **15:57:42**, après la sauvegarde. La base source n'a pas changé (2 lignes, 150000).
2. Restauration du même fichier dans `afriops_dr_recovered` : **le wallet 999 est absent** (2 lignes, 150000).

Conclusion : tout ce qui est écrit après la sauvegarde est perdu. Avec une sauvegarde logique ponctuelle, **la perte maximale est l'intervalle entre deux sauvegardes**. Elle ne peut donc pas garantir un RPO de 5 minutes, sauf à sauvegarder toutes les 5 minutes, ce qui est mal adapté. Il faut une **réplication continue** (streaming ou archivage WAL).

Contrôles d'intégrité (nombre de lignes, somme, md5) : utiles, mais insuffisants. Ils ne vérifient ni les contraintes entre tables, ni les index, ni les droits, ni la cohérence métier (par exemple des soldes qui concordent avec les transactions).

## 3. Tests de dépendances (un service arrêté à la fois)

Détail : `tests_dependances.csv`.

| Service arrêté | Paiement pendant l'arrêt | Impact | Reprise |
|---|---|---|---|
| Grafana | **200** (OK) | Perte des tableaux de bord uniquement, port 3000 indisponible | Paiement OK, retour en ~2 s |
| Prometheus | **200** (OK) | Perte de collecte, de visibilité et d'alertes pendant l'arrêt | Retour en ~2 s |
| Customer | **503** | Paiement impossible | Paiement 200 en ~2 s |
| Wallet | **503** | Paiement impossible | Paiement 200 en ~2 s (db attendue saine) |
| db | **503** | Paiement impossible (wallet ne peut lire les soldes) | Paiement 200 en ~2 s |

Lecture :
- **Services critiques pour le métier** : customer, wallet, db (et payment lui-même). Chacun est un point de défaillance unique.
- **Services de visibilité** : Prometheus et Grafana. Leur panne ne casse pas les paiements, mais elle rend aveugle : une panne simultanée d'un service critique ne serait **ni détectée ni alertée**. À traiter en risque.
- Reprise très rapide (≈ 2 s) car les conteneurs sont déjà construits et la base garde ses données sur le volume `dbdata`. En production, ce temps inclut la détection, la décision et la bascule, donc il est bien supérieur.
- Après les tests, les 6 services sont Up (db en cours de contrôle de santé à l'instant de la lecture, paiement de contrôle = 200).

## 4. Plan DR proposé (architecture cible)

Le kit ne déploie ni réplication ni site de secours : c'est une **proposition**.

| Composant | Site principal | Site de secours | Bascule / contrôle |
|---|---|---|---|
| Accès / LB | Load balancer actif | Load balancer en attente | DNS ou IP flottante, contrôle de santé |
| Applications | ≥ 2 réplicas payment, customer, wallet | ≥ 2 réplicas identiques | Déploiement identique, bascule du trafic |
| PostgreSQL | Primary | Standby en réplication continue (streaming) | Promotion du standby (outil de type Patroni), contrôle du retard de réplication |
| Monitoring | Prometheus + Grafana | Prometheus + Grafana indépendants | Chaque site supervise l'autre |
| Sauvegardes | Dump + archivage WAL | Copie **hors site**, chiffrée | Test de restauration périodique |

Flux : clients → LB → applications → primary ; primary → standby (réplication) ; WAL et dumps → stockage hors site.
SPOF résiduels : le mécanisme de décision de bascule (humain ou outil), le DNS, et la réplication elle-même (un retard augmente la perte).
Retour au site principal : resynchroniser l'ancien primary comme standby, vérifier le retard à zéro, puis basculer dans une fenêtre planifiée.

## 5. RTO et RPO

| Objectif | Cible | Constat |
|---|---|---|
| RTO | 30 min | Restauration locale mesurée à 0,5 s sur 2 lignes. **Non représentatif** : une vraie base est bien plus volumineuse, et il faut ajouter détection, décision, bascule applicative et vérification |
| RPO | 5 min | Une sauvegarde logique périodique ne le garantit pas (voir 4A). Il faut une réplication continue ou un archivage WAL ≤ 5 min |

Recommandation : réplication streaming vers un standby, archivage WAL hors site, test de restauration complet chaque mois avec chronométrage, et runbook de bascule répété.

## 6. Runbook de restauration (résumé)

1. **Prérequis** : fichier de sauvegarde vérifié, accès `db`, base cible **distincte**.
2. Sauvegarde : `pg_dump -U lab -d afriops -f /tmp/backup.sql`, puis copie hors du conteneur, **chiffrement** et copie hors site.
3. Restauration : `createdb` d'une nouvelle base, puis `psql -v ON_ERROR_STOP=1 -f backup.sql`.
4. Contrôle : nombre de lignes, somme, empreinte md5, test métier (paiement de contrôle).
5. Rétention (à définir : par exemple 7 quotidiennes et 4 hebdomadaires), test de restauration mensuel, responsable : SRE.
6. Preuve : durée chronométrée et résultat des comparaisons consignés.

## 7. État laissé sur le laboratoire
Trois bases de test restent dans PostgreSQL : `afriops_restore`, `afriops_dr_test`, `afriops_dr_recovered`. Elles sont inoffensives. Pour les retirer : `docker compose exec db dropdb -U lab NOM_BASE` (ne jamais toucher à `afriops`).
