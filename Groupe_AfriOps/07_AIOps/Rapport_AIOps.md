# TP 7 – Detect, Predict & Resolve (version améliorée)

Chaîne : **Collect → Detect → Recommend → Approbation humaine → Resolve & Verify**. Le programme ne lance **aucune** commande de remédiation : un humain approuve, un humain exécute, puis la reprise est vérifiée et consignée.

## 1. Ce qui a été amélioré, et pourquoi

| Défaut constaté | Amélioration | Preuve |
|---|---|---|
| Le « cas normal » sortait **CRITICAL** : le P95 sur 5 min contenait encore l'incident précédent | Fenêtre de **1 min** et **médiane de 3 relevés** | Cas B, V1 à V3 : état sain = NORMAL |
| L'approbation restait toujours « pending » | Cycle **décision → approbation nommée → vérification de reprise**, avec identifiant | Cas C, E, historique |
| On pouvait « vérifier » sans approbation | Vérification **refusée** sans approbation ; un refus la bloque ; approbateur obligatoire ; une décision NORMAL n'en demande pas | Tests unitaires |
| Cible DOWN, Prometheus injoignable, absence de trafic non distingués | État explicite avec note : **UNKNOWN, jamais NORMAL par défaut** | Cas A, tests |
| Le ML synthétique se trompait sur le labo réel | **Référence statistique mesurée sur le labo sain**, indicative, qui nomme la métrique en cause (voir §3.2) | Validation V1 à V5 |
| Un relevé prenait **10,5 s** sous Windows | `localhost` est remplacé par `127.0.0.1` (IPv6 faisait perdre 2 s par requête) : **0,3 s**, soit 35 fois plus vite | Mesure, test unitaire |
| Aucune aide à l'opérateur | Chaque action est accompagnée d'une ligne de **runbook** (texte, jamais exécuté) | Sortie du pipeline |
| 26 tests | **84 tests** `pytest`, sans dépendance à scikit-learn | `resultats_tests.txt` |

## 2. Fichiers

| Fichier | Rôle |
|---|---|
| `decision.py` | Règles NORMAL / WARNING / CRITICAL / UNKNOWN, seuils modifiables, journal d'audit, approbation, vérification |
| `prometheus_collect.py` | Requêtes Prometheus (bibliothèque standard), série absente ou non finie → `None`, médiane de plusieurs relevés |
| `train_baseline.py` | Construit la **référence statistique** du labo sain à partir de relevés réels |
| `main_aiops.py` | Pipeline en ligne de commande : évaluer, approuver ou refuser, vérifier, historique |
| `test_aiops.py`, `test_baseline.py` | 84 tests `pytest` |
| `baseline_lab.json` | Référence mesurée (médiane, écart robuste, plage, seuil `k`) |
| `decisions.jsonl`, `decisions_calibration.jsonl`, `demo_*.txt`, `resultats_tests.txt` | Preuves des démonstrations |
| `recommendation.py` | Moteur à règles de départ du guide (inchangé) |

Utilisation (depuis l'hôte, laboratoire lancé) :

```bat
set PROM_URL=http://localhost:9090
python train_baseline.py --samples 40 --interval 5      # avec du trafic SAIN en continu
python main_aiops.py                                    # évalue et consigne une décision
python main_aiops.py --approve ID --approver "Lead" --executed "docker compose start wallet" --verify
python main_aiops.py --history
```

## 3. Résultats

### 3.1 Tests : 84 / 84 réussis

Attendus écrits avant l'exécution : cas du guide, frontières des seuils, entrées invalides, réponses Prometheus simulées, cycle d'approbation, statistiques robustes, frontière exacte du seuil `k`.

**Les tests ont-ils une valeur ?** Le code a été cassé volontairement sur une copie, à plusieurs endroits. Sur la première série (5 erreurs) et sur la référence statistique (6 erreurs), chaque erreur fait échouer au moins un test, à deux exceptions près : une lacune réelle (frontière `>` contre `>=`, comblée par un test ajouté) et un mutant **équivalent** (retirer le contrôle « relevé complet » ne change rien, car un relevé incomplet est déjà rejeté par les règles).

### 3.2 Calibrer le ML sur des mesures réelles : un échec, puis une autre approche

**Essai 1 : Isolation Forest entraîné sur 38 relevés réels du labo sain** (`demo_essai_isolation_forest.txt`). Résultat : le modèle signalait « anomalie » dans **tous** les scénarios, y compris deux états sains, malgré 0 fausse alerte sur le jeu de contrôle (qui venait de la même session, donc optimiste). Les scores bruts montrent pourquoi : états sains autour de −0,003 à −0,006 (à peine sous le seuil par défaut), panne à −0,095. Le modèle séparait, mais son seuil binaire était trop tendu avec si peu de points. Une marge fixe sous le pire relevé sain a ensuite rendu le détecteur **aveugle** (0 panne détectée sur 3 en test), et surtout une panne de latence à **CPU typique** obtenait le même score (−0,0063) que le pire état sain. Conclusion : Isolation Forest n'est pas adapté à quelques dizaines de relevés dont une seule métrique dévie. **Abandonné.**

**Essai 2 : référence statistique robuste** (`train_baseline.py`). Pour chaque métrique : médiane et écart robuste (MAD) mesurés sur le labo sain ; une valeur est signalée si elle s'écarte de plus de `k` écarts (`k` = 5, ou 1,25 fois le pire relevé sain si plus grand). Avantages : adaptée à peu de données, **dit quelle métrique dévie et de combien**, aucun fichier pickle à charger.

Référence mesurée (38 relevés sains, trois niveaux de charge) : CPU médian 5,1 % (écart 3,2, plage 1,4 à 12,3), latence médiane 143 ms (écart 76, plage 74 à 220), `k` = 5.

**Validation sur des scénarios neufs** (`demo_calibrage.txt`, `decisions_calibration.jsonl`) :

| Scénario | Règles | Référence saine | Lecture |
|---|---|---|---|
| V1 sain, 1 générateur | NORMAL | non anormal (cpu −0,8 ; latence −1,1) | correct |
| V2 sain, 2 générateurs | NORMAL | non anormal (cpu −0,1 ; latence −1,0) | correct |
| V3 sain, 3 générateurs | NORMAL | non anormal (cpu 0,5 ; latence −1,2) | correct |
| V4 forte charge, 8 générateurs (jamais vue) | NORMAL | non anormal (cpu 3,7 < 5) mais **hors plage** pour le CPU | nouveauté signalée sans fausse alerte |
| V5 panne : `wallet` arrêté | **CRITICAL** | **anormal : latence à 60,4 écarts** | panne détectée, métrique nommée |

La référence reste **indicative** : elle n'a aucun effet sur l'état décidé par les règles (testé).

## 4. Limites, à dire clairement

- **La référence vient d'une seule session** de 38 relevés consécutifs, donc fortement corrélés. Les chiffres de contrôle (0 fausse alerte sur 8) sont optimistes ; ceux de la validation V1 à V5 sont plus fiables, mais cinq scénarios restent peu.
- **Ce n'est pas une validation totalement indépendante** : j'ai conçu la règle (`k`, jeu de pannes) après avoir vu l'échec d'Isolation Forest sur S1 à S4. Seule V5 est vraiment différente (panne de `wallet` au lieu de `customer`).
- **Pour la latence, la référence apporte peu au-delà des règles** : l'écart est large (76 ms), donc le seuil `k` = 5 tombe vers 520 ms, presque le seuil WARNING des règles (500 ms). Sa valeur est de nommer la métrique et de repérer les situations jamais vues (charge).
- **Le signal « hors plage » est bruyant** : V1 à V3 le déclenchent pour la latence parce qu'elle est *plus basse* que la plus basse vue en entraînement, ce qui n'est pas un problème. À restreindre au dépassement vers le haut.
- **L'erreur n'est pas comparée** : elle vaut 0 sur toute la base saine, donc rien à apprendre. Les pannes « erreurs seules » ne sont vues que par les règles.
- **La vérification de reprise demande d'attendre une fenêtre complète (1 min)** après la réparation.
- **Un seul scénario de panne simulé par type**, et des seuils de règles qui restent des hypothèses pédagogiques.
- Le journal est un fichier local sans signature : pas de valeur d'audit probante en l'état.

## 5. Roadmap 30 / 60 / 90 jours (mise à jour)

- **30 j** : refaire la référence sur plusieurs jours et plusieurs niveaux de charge ; restreindre « hors plage » au dépassement vers le haut ; calibrer les seuils de règles ; alertes `PaymentDown` et taux d'erreur côté Prometheus.
- **60 j** : approbation depuis un canal d'astreinte ; journal centralisé et horodaté de façon fiable ; tests exécutés par la CI.
- **90 j** : référence versionnée avec suivi de dérive ; runbooks exécutables après approbation seulement ; retour arrière de la référence testé.

## 6. Architecture (proposition)

Collecte Prometheus (relevés multiples, médiane) → règles (état) + écart à la référence saine (indicatif) → recommandation avec runbook → **approbation nommée** → action manuelle → **vérification de reprise** → journal d'audit. Aucune étape ne remédie automatiquement.
