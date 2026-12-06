# TP 7 – Detect, Predict & Resolve

Chaîne : Collect → Detect → Recommend → **Approbation humaine** → Resolve & Verify. Aucune commande n'est lancée automatiquement.

## Fichiers
| Fichier | Rôle |
|---|---|
| `recommendation.py` | Moteur de règles de départ (exécuté dans le conteneur : 3 recommandations pour 97 / 1850 / 0,25) |
| `decision.py` | États NORMAL / WARNING / CRITICAL / UNKNOWN + journal d'audit JSONL |
| `prometheus_collect.py` | Interroge l'API Prometheus ; renvoie `None` si série absente ou non finie |
| `main_aiops.py` | Pipeline : collecte → décision → approbation en attente |
| `test_decision.py` | 26 tests (cas du guide, frontières, entrées invalides) |
| `resultats_tests.txt`, `demo_pipeline.txt`, `decisions.jsonl` | Preuves |

## 1. Tests : 26/26 réussis
Cas du guide : (35,120,1 %) NORMAL ; (75,600,6 %) WARNING ; (97,1850,25 %) CRITICAL ; (30,1500,1 %) CRITICAL ; (90,100,0 %) CRITICAL.

Frontières (le seuil lui-même n'est **pas** dépassé, la valeur juste au-dessus l'est) :

| Indicateur | Valeur | État |
|---|---|---|
| CPU | 70 / 70,1 / 85 / 85,1 | NORMAL / WARNING / WARNING / CRITICAL |
| Latence | 500 / 501 / 1000 / 1001 | NORMAL / WARNING / WARNING / CRITICAL |
| Erreur | 0,05 / 0,051 / 0,10 / 0,101 | NORMAL / WARNING / WARNING / CRITICAL |
| Invalides | None, négatifs, erreur > 1, NaN, inf | UNKNOWN |

## 2. Test sur le système réel (métriques Prometheus)

| Situation | Résultat du pipeline |
|---|---|
| Sans trafic récent | Taux d'erreur = **None** (dénominateur nul) → l'état ne sera jamais NORMAL par défaut, il sera UNKNOWN |
| « Cas normal » avec trafic sain | **CRITICAL (Inspect dependencies)** : voir limite ci-dessous |
| wallet arrêté, paiements en échec | **CRITICAL** (Inspect dependencies, Open incident), approbation `pending` |
| wallet relancé | payment/1 = 200, reprise vérifiée |

**Limite découverte** : le « cas normal » est sorti CRITICAL car la latence P95 est calculée sur **5 minutes** et la fenêtre contenait encore l'incident INC-001 survenu 3 minutes plus tôt (P95 mesuré : 3 937 ms, cohérent avec les délais d'attente de 4 s). Ce n'est pas un défaut du code de décision, mais de la **fenêtre de mesure** : un indicateur lissé reste « sale » après un incident. Pistes : fenêtre plus courte pour la décision (par exemple 1 min), combiner plusieurs fenêtres, ou attendre une période de calme avant de conclure à la normalité.

## 3. Validation humaine (Human in the loop)
- `audit()` consigne : horodatage, entrées, état, actions, approbation (`pending`, ou `approved by X`), action exécutée et preuve de reprise.
- Rôles : le **Lead** approuve ou refuse ; le **DevOps** exécute manuellement ; le **SRE** vérifie le retour à la normale.
- Le journal contient 6 décisions (`decisions.jsonl`), toutes en attente d'approbation hors NORMAL.

## 4. Limites
- Seuils pédagogiques (hypothèses), non calibrés.
- Moteur à règles distinct du modèle ML : il faut décider comment combiner les deux (par exemple le ML déclenche une alerte précoce, la règle confirme).
- Pas de réentraînement ni de gestion de saison.
- Le collecteur dépend de la disponibilité de Prometheus : s'il tombe, le pipeline donne UNKNOWN (comportement voulu).

## 5. Roadmap 30 / 60 / 90 jours
- **30 j** : seuils calibrés sur des données réelles, fenêtre de décision revue, alertes `PaymentDown` et taux d'erreur.
- **60 j** : intégration au canal d'astreinte avec bouton d'approbation, journal d'audit centralisé, tests automatisés dans la CI.
- **90 j** : modèle versionné avec suivi de dérive, runbooks liés aux recommandations, bascule/rollback du modèle testés.

## 6. Architecture industrialisée (proposition)
Collecte (Prometheus) → pipeline de données (contrôle qualité) → décision (règles + modèle versionné) → recommandation → **approbation humaine** → exécution manuelle ou semi-automatique par runbook → vérification → journal d'audit. Le monitoring du modèle (dérive, taux d'alertes) boucle vers le réentraînement.
