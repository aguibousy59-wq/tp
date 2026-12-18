# TP 8 – Comité de direction : plan de présentation (6 slides)

Présentateur : Technology Lead. Durée cible : 5 à 6 minutes + questions. Chaque chiffre ci-dessous provient des mesures du laboratoire local ; ce qui est une hypothèse est marqué **(hyp.)**. Ce plan correspond à [08_Executive_Presentation.pptx](08_Executive_Presentation.pptx) (version mise à jour après les améliorations des TP 2 à 6).

## Slide 1 – Executive Summary

- La capacité n'est pas le problème : **≈ 120 req/s mesurés** (test par paliers local) contre 40 TPS visés **(hyp.)**, soit ×3. La disponibilité l'est : une panne de la base ou d'un service interne coupe 100 % des paiements.
- Priorité immédiate : détecter plus vite. Priorité à 90 jours : supprimer les points de défaillance uniques.
- **Décision demandée** : financer redondance de la base et optimisation (55 M FCFA sur 60 M, **hyp.**).
- Réserve à dire à voix haute : générateur de charge et laboratoire sur la même machine, paiement simulé.

## Slide 2 – Production Health & KPI

| KPI | Mesure |
|---|---|
| Capacité mesurée à saturation | ≈ 120 req/s (×3 la cible de 40 TPS **(hyp.)**) |
| Latence P95 à 35 et 59 req/s (1 et 2 clients) | 35 à 41 ms |
| Latence P95 à saturation (60 clients) | 820 ms, près de la limite de 1 s **(hyp.)** |
| Blocage ponctuel | ≈ 16 s sur tous les clients, **non expliqué, non reproduit** (2 rejeux : 0 erreur) |

Ne pas citer les CPU de `docker stats` (valeurs supérieures à 100 % non élucidées). KPI DG : disponibilité, succès, erreurs, P95 ; KPI NOC : CPU, mémoire, cibles.

## Slide 3 – Incidents et impacts business

- INC-001 : service customer arrêté, 100 % des paiements en échec pendant ≈ 29 s ; réparé par un redémarrage ciblé, aucune perte de données.
- **Constat clé** : l'alerte du kit s'est déclenchée **après** la reprise ; seul le signalement humain a détecté la panne.
- **Corrections testées** : règles évaluées toutes les 10 s (Firing ≈ 40 s après la première erreur, contre ≈ 90 s) et sonde de paiement de bout en bout (alerte à ≈ 10 s). Scénarios différents (wallet pour les règles, customer pour la sonde) : ordre de grandeur seulement.
- Un paiement en échec dure ≈ 4 s (délai de `payment`), ce qui ralentit toute détection.
- Budget SLA 99,95 % : **21,6 min/mois** ≈ 2 250 transactions ; un incident de 30 min (le RTO) le dépasse.

## Slide 4 – Résilience et risques

- SPOF : base PostgreSQL, customer, wallet, payment (aucun réplica).
- Sauvegarde/restauration validées sur des volumes croissants : 100 000, 1 M et 3 M de lignes (311 Mo) restaurés en 0,6 s, 2,6 s et 9 s, contenu identique. Extrapolation, non mesurée : un an de transactions en quelques minutes.
- La restauration n'est pas ce qui consomme un RTO de 30 min ; la détection, la décision et la bascule, **non mesurées ici**, le consomment. **Le RPO de 5 min n'est pas garanti** par une sauvegarde ponctuelle (démontré avec le wallet 999).
- Prometheus/Grafana ne bloquent pas les paiements, mais leur panne rend l'équipe aveugle.
- Cible proposée : standby PostgreSQL en réplication, 2 sites, bascule documentée (schéma : `04_Backup_Restore/DR_Architecture.pdf`).

## Slide 5 – Résultats Data & AIOps

- Le contrôle qualité a trouvé un défaut dans **notre propre** méthode de détection de dérive : première version (PSI seul) = **94 %** de fausses alertes sur des données sans dérive ; version finale (PSI + test KS) = **1,9 %** (19 sur 1 000, données synthétiques).
- Le modèle entraîné sur des données fictives **ne recouvre pas du tout** le laboratoire réel (CPU 2 % contre 20 à 50 % à l'entraînement, KS = 1,0) : il classait des états sains en anomalie.
- Remplacé par une référence statistique mesurée sur le laboratoire sain : panne de wallet détectée avec la métrique nommée (latence, 60 écarts). **Réserve : 38 relevés d'une seule session.**
- Moteur de décision : 84 tests, avec toujours une **validation humaine** avant action.

## Slide 6 – Recommandations et investissements

| Horizon | Action |
|---|---|
| Immédiat (J+1 à J+7) | Règles évaluées toutes les 10 s, sonde de paiement en continu, redémarrage automatique |
| 30 j | Pool de connexions à tester (hypothèse tirée du code), test de charge hors machine, runbooks |
| 90 j | Réplication PostgreSQL, 2 réplicas des services, modèle recalibré, dérive suivie |

Budget fictif : **A (optimisation 20 M) + B (redondance DB 35 M) = 55 M** ; D (capacité) écartée : la capacité mesurée couvre déjà ≈ ×3 la cible. Le gain de A reste à mesurer.

## Questions probables des autres groupes

- **CFO** : quel gain pour 55 M ? Réponse honnête : non chiffré, à valider par test hors machine locale (P95 < 1 s à 40 TPS, bascule < 30 min).
- **COO** : quelle continuité ? RTO 30 min non démontré en réel ; seules la restauration des données et la détection ont été chronométrées.
- **CISO** : accès et traçabilité ? Journal d'audit des décisions ; le mot de passe Grafana par défaut est à changer ; aucun secret réel dans le kit.
- **Business** : qualité de service ? 0 erreur sur les paliers de charge (hors un blocage non expliqué) ; non prouvé aux pics réels ni avec de vraies écritures.

## Rétrospective (à compléter par chaque membre)

Ce que j'ai réalisé, ce que j'ai appris, une erreur à éviter, une amélioration. Erreurs à éviter déjà identifiées : se fier à `/health` ou à `up = 1` comme preuve que le paiement fonctionne ; valider une méthode de détection sans contrôle négatif.
