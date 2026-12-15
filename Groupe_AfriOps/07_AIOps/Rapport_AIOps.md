# TP 7 – Detect, Predict & Resolve (version améliorée)

Chaîne : **Collect → Detect → Recommend → Approbation humaine → Resolve & Verify**. Le programme ne lance **aucune** commande de remédiation : un humain approuve, un humain exécute, puis la reprise est vérifiée et consignée.

## 1. Ce qui a été amélioré, et pourquoi

| Défaut constaté dans la première version | Amélioration | Preuve |
|---|---|---|
| Le « cas normal » sortait **CRITICAL** : le P95 sur 5 min contenait encore l'incident précédent | Fenêtre de mesure ramenée à **1 min**, et **médiane de 3 relevés** pour lisser un pic isolé | Cas B ci-dessous : état sain = NORMAL |
| L'approbation restait toujours « pending » | Cycle complet **décision → approbation nommée → vérification de reprise**, avec identifiant de décision | Cas C, E, historique |
| On pouvait « vérifier » sans approbation | La vérification est **refusée** sans approbation consignée ; un refus bloque aussi la vérification ; approbateur obligatoire ; une décision NORMAL n'en demande pas | Tests unitaires |
| Cible DOWN, Prometheus injoignable et absence de trafic n'étaient pas distingués | État explicite pour chaque cas, avec une note : **UNKNOWN, jamais NORMAL par défaut** | Cas A, tests |
| Aucune aide à l'opérateur | Chaque action est accompagnée d'une ligne de **runbook** (texte, jamais exécuté) | Sortie du pipeline |
| Le modèle ML n'était pas branché | **Signal ML indicatif**, affiché à part, sans effet sur l'état (voir limite §4) | Cas B, C |
| 26 tests sur la seule fonction de décision | **48 tests** `pytest` : décision, collecteur simulé, agrégation, cycle d'approbation, pipeline de bout en bout | `resultats_tests.txt` |
| Journal dans `/tmp`, adresse Prometheus codée en dur | `AIOPS_LOG` et `PROM_URL` : fonctionne depuis l'hôte (`http://localhost:9090`) comme depuis Docker | Démonstration sur l'hôte |

## 2. Fichiers

| Fichier | Rôle |
|---|---|
| `decision.py` | Règles NORMAL / WARNING / CRITICAL / UNKNOWN, seuils modifiables, journal d'audit, approbation, vérification |
| `prometheus_collect.py` | Requêtes Prometheus (bibliothèque standard), série absente ou non finie → `None`, médiane de plusieurs relevés |
| `main_aiops.py` | Pipeline en ligne de commande : évaluer, approuver ou refuser, vérifier, afficher l'historique |
| `test_aiops.py` | 48 tests `pytest` |
| `recommendation.py` | Moteur à règles de départ du guide (inchangé) |
| `decisions.jsonl`, `demo_pipeline.txt`, `resultats_tests.txt` | Preuves de la démonstration |

Utilisation (depuis l'hôte, laboratoire lancé) :

```bat
set PROM_URL=http://localhost:9090
python main_aiops.py                                   # évalue et consigne une décision
python main_aiops.py --approve ID --approver "Lead" --executed "docker compose start customer" --verify
python main_aiops.py --history

```

## 3. Résultats

### Tests : 48 / 48 réussis

Les attendus ont été écrits avant l'exécution : cas du guide, frontières (CPU 70 / 70,1 / 85 / 85,1, latence 500 / 501 / 1000 / 1001, erreur 0,05 / 0,051 / 0,10 / 0,101), entrées invalides (None, négatifs, erreur > 1, NaN, infini, booléen, texte), réponses Prometheus simulées, cycle d'approbation.

**Les tests ont-ils une valeur ?** J'ai cassé volontairement le code sur une copie, à 5 endroits (seuil `>=` au lieu de `>`, approbateur non vérifié, vérification sans approbation acceptée, NaN accepté, note « pas de trafic » supprimée) : **les 5 erreurs ont fait échouer au moins un test**.

### Scénario sur le laboratoire réel (`demo_pipeline.txt`)

| Cas | Situation | Résultat |
|---|---|---|
| A | Aucun trafic récent | **UNKNOWN** + note « aucun trafic », au lieu d'un faux NORMAL |
| B | Trafic sain | **NORMAL** (corrige le défaut de la version précédente) |
| C | `customer` arrêté, paiements en échec | **CRITICAL** : Inspect dependencies, Open incident ; approbation en attente |
| D | Approbation avec un approbateur vide | **Refusée** |
| E | Le Lead approuve, le DevOps redémarre `customer` à la main, vérification après une fenêtre complète | **REPRISE PROUVÉE**, cycle = `recovered` |

Historique consigné : décision CRITICAL (08:58:44) → approbation par « Lead (Technology Lead) » (08:59:55) → vérification NORMAL (09:00:34).

## 4. Limites, à dire clairement

- **Le signal ML est faux sur ce laboratoire** : il signale « anomalie » même quand l'état est sain (cas B). Cause : le modèle a été entraîné sur des données synthétiques (CPU 20 à 50 %, latence 80 à 200 ms) alors que le laboratoire réel tourne à ~3 % de CPU. Il reste donc **indicatif, sans effet sur l'état**. Pour lui faire confiance, il faut le réentraîner sur une base de référence mesurée sur le laboratoire sain.
- **La vérification de reprise demande d'attendre une fenêtre complète** (1 min) après la réparation : avant cela, les erreurs de la panne sont encore dans la fenêtre glissante et l'état reste CRITICAL. C'est le compromis assumé de la fenêtre courte : plus réactive, mais jamais instantanée.
- **Un seul scénario réel** (une panne de `customer`). Les seuils (70/85 % CPU, 500/1000 ms, 5/10 % d'erreurs) restent des hypothèses pédagogiques non calibrées.
- **Le CLI ne permet pas de « vérifier sans approuver »** : la vérification n'est accessible qu'avec `--approve`. La règle « pas de vérification sans approbation » est testée au niveau du code, pas en démonstration réelle.
- Le journal est un fichier local, sans signature : il n'a pas de valeur d'audit probante en l'état.
- Médiane de 3 relevés : plus robuste qu'un relevé unique, mais cela ajoute ~10 s à chaque évaluation.

## 5. Roadmap 30 / 60 / 90 jours (mise à jour)

- **30 j** : réentraîner le modèle sur une base de référence réelle ; calibrer les seuils sur plusieurs semaines de données ; alertes `PaymentDown` et taux d'erreur côté Prometheus.
- **60 j** : approbation depuis un canal d'astreinte (bouton) ; journal centralisé et horodaté de façon fiable ; tests exécutés par la CI (déjà collectés depuis la racine).
- **90 j** : modèle versionné avec suivi de dérive ; runbooks exécutables après approbation seulement ; bascule et retour arrière du modèle testés.

## 6. Architecture (proposition)

Collecte Prometheus → relevés multiples et médiane → règles (état) + signal ML indicatif → recommandation avec runbook → **approbation nommée** → action manuelle → **vérification de reprise** → journal d'audit. Aucune étape ne remédie automatiquement.
