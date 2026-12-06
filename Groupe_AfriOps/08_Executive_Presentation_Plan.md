# TP 8 – Comité de direction : plan de présentation (6 slides)

Présentateur : Technology Lead. Durée cible : 5 à 6 minutes + questions. Chaque chiffre ci-dessous provient des mesures du laboratoire ; ce qui est une hypothèse est marqué **(hyp.)**.

## Slide 1 – Executive Summary
- La plateforme de paiement fonctionne et supporte la charge testée (4,4 req/s, 0 erreur), mais **n'est pas prête pour la production** : une panne de la base ou d'un service interne coupe 100 % des paiements.
- Priorité immédiate : détecter plus vite. Priorité à 90 jours : supprimer les points de défaillance uniques.
- **Décision demandée** : financer redondance de la base et optimisation (55 M FCFA sur 60 M, hyp.).

## Slide 2 – Production Health & KPI
| KPI | Mesure |
|---|---|
| Succès de paiement (charge testée) | 100 % |
| Latence P95 | 190-225 ms |
| Débit maximal testé | 4,4 req/s (cible 40 TPS **(hyp.)**, non démontrée) |
| CPU payment à 4,4 req/s | 21 % d'un cœur |
Capture : dashboard Grafana. KPI DG : disponibilité, succès, erreurs, P95 ; KPI NOC : CPU, mémoire, cibles.

## Slide 3 – Incidents et impacts business
- INC-001 : service customer arrêté, 100 % des paiements en échec pendant ≈ 29 s ; réparé par un redémarrage ciblé, aucune perte de données.
- **Constat clé** : l'alerte s'est déclenchée **après** la reprise ; seul le signalement humain a détecté la panne.
- Budget SLA 99,95 % : **21,6 min/mois** ≈ 2 250 transactions ; un incident de 30 min (le RTO) le dépasse.

## Slide 4 – Résilience et risques
- SPOF : base PostgreSQL, customer, wallet, payment (aucun réplica).
- Sauvegarde/restauration validées (0,5 s, contenu identique), mais **le RPO de 5 min n'est pas garanti** par une sauvegarde ponctuelle (démontré avec le wallet 999).
- Prometheus/Grafana ne bloquent pas les paiements, mais leur panne rend l'équipe aveugle.
- Cible proposée : standby PostgreSQL en réplication, 2 sites, bascule documentée.

## Slide 5 – Résultats Data & AIOps
- Détection d'anomalies : 2 faux positifs sur 40 (5 %) à contamination 0,05 ; 0 à 0,01 ; 5 à 0,10.
- Moteur de décision : 26/26 tests, avec toujours une **validation humaine** avant action.
- Limites : données synthétiques ; une fenêtre de 5 min a classé CRITICAL un état sain juste après un incident.

## Slide 6 – Recommandations et investissements
| Horizon | Action |
|---|---|
| Immédiat (J+1 à J+7) | `evaluation_interval: 10s`, alertes PaymentDown et taux d'erreur, sonde de paiement de bout en bout, `restart: unless-stopped` |
| 30 j | Test de charge par paliers jusqu'à saturation, runbooks |
| 90 j | Réplication PostgreSQL, 2 réplicas des services, modèle versionné |
Budget fictif : **A (optimisation 20 M) + B (redondance DB 35 M) = 55 M** ; D (capacité) reportée tant que la saturation n'est pas mesurée.

## Questions probables des autres groupes
- **CFO** : quel gain pour 55 M ? Réponse honnête : non chiffré, à valider par test (P95 < 1 s à 40 TPS, bascule < 30 min).
- **COO** : quelle continuité ? RTO 30 min non démontré en réel ; seule la restauration locale a été chronométrée.
- **CISO** : accès et traçabilité ? Journal d'audit des décisions ; le mot de passe Grafana par défaut est à changer ; aucun secret réel dans le kit.
- **Business** : qualité de service ? 100 % de succès sur charge faible ; non prouvé aux pics.

## Rétrospective (à compléter par chaque membre)
Ce que j'ai réalisé, ce que j'ai appris, une erreur à éviter, une amélioration. Erreur à éviter déjà identifiée : se fier à `/health` ou à `up = 1` comme preuve que le paiement fonctionne.
