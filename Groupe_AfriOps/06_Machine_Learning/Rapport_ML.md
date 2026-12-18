# TP 6 – DataOps et Machine Learning

Données **synthétiques** (200 lignes : cpu, latence en ms, taux d'erreur en fraction, pas en %). 160 lignes d'entraînement, 40 de validation « normale ». Fichiers : `telemetry.csv`, `model_v1.joblib` (exportés du conteneur), `aiops_experiment.py` (n'écrit aucun fichier, donc les artefacts de référence restent intacts).

## 1. Exécution de référence (conteneur)
- 2 observations normales sur 40 signalées (5 %) : **identique à la recette du guide**.
- Prévision CPU à 2 intervalles : **84,0 %** (tendance synthétique `40 + 4i`) : identique.
- Exemple `[35, 120, 0.01]` → normal ; `[97, 1850, 0.25]` → anomalie, avec « validation humaine ».

## 2. Modèle de référence sur les 4 cas du guide

| CPU % | Latence ms | Erreur (fraction) | Prédiction |
|---|---|---|---|
| 30 | 100 | 0,005 | **Normal** |
| 60 | 250 | 0,02 | **Anomalie** |
| 85 | 900 | 0,10 | **Anomalie** |
| 99 | 2500 | 0,30 | **Anomalie** |

## 3. Effet du paramètre `contamination`

| contamination | Faux positifs (holdout /40) | Cas 60/250/0,02 | Cas 30/100/0,005 |
|---|---|---|---|
| 0,01 | **0** | Anomalie | Normal |
| 0,05 (référence) | **2** | Anomalie | Normal |
| 0,10 | **5** | Anomalie | Normal |

Les quatre cas de test sont classés de la même façon ; **seul le nombre de faux positifs change** (0 → 2 → 5, soit 0 %, 5 %, 12,5 %). Un taux de contamination élevé génère des alertes inutiles (fatigue d'alerte) ; un taux trop bas risque de manquer de vraies anomalies, point non testé ici faute de vraies anomalies étiquetées.

## 4. Prévision et dérive
Avec la pente 2 au lieu de 4, la prévision à deux intervalles passe de **84 % à 62 %**. Un modèle linéaire dépend entièrement de la tendance supposée : si la charge change de régime, la prévision devient fausse sans prévenir.

## 5. Limites et honnêteté sur les résultats
- **Le cas 60 / 250 / 0,02 est « anomalie »** alors que ces valeurs sont raisonnables : elles sortent juste de la plage d'entraînement (CPU 20-50 %, latence 80-200 ms). Le modèle apprend « ce qui ressemble aux données vues », pas « ce qui est dangereux » : faux positif probable en production.
- **Aucune anomalie réelle n'a été vue à l'entraînement** (non supervisé, données propres). On ne peut donc pas mesurer le rappel (anomalies manquées).
- Les données sont synthétiques et uniformes : les résultats **ne prouvent aucune performance en production**.
- Qualité des données : unités (fraction vs %), valeurs manquantes, fréquence d'échantillonnage à contractualiser.
- Dérive : saisonnalité (fins de mois, jours de paie) non représentée.
- Sécurité : ne charger avec `joblib` que des modèles produits par soi-même.

## 6. Industrialisation (proposition)
Contrat de données (nom, unité, fréquence, traitement des manquants), versionnement du modèle (`model_v1`, `v2`…), jeu de validation figé, suivi de la dérive (distribution des entrées, taux d'alertes), seuil de déclenchement d'un réentraînement, retour arrière vers la version précédente, propriétaire nommé (Data & AI).

Les deux premiers éléments de cette liste (contrat de données et suivi de la dérive) sont **implémentés et testés** dans les sections 7 et 8.

## 7. Contrat de données (implémenté)

[contrat_donnees.json](contrat_donnees.json) définit, pour chaque colonne, l'unité, les bornes, la fréquence (5 s) et le traitement des manquants. La règle centrale : **une ligne invalide est rejetée, jamais corrigée** ; une valeur absente n'est pas un zéro.

| Colonne | Unité | Bornes | Piège évité |
|---|---|---|---|
| `cpu` | % d'un cœur du conteneur payment | 0 à 1200 | peut dépasser 100 (plusieurs cœurs) |
| `latency_ms` | ms, P95 côté serveur | 0 à 60 000 | |
| `error_rate` | **fraction** entre 0 et 1 | 0 à 1 | 5 % saisi « 5 » au lieu de 0,05 est rejeté |

## 8. Contrôle de dérive (mesuré sur le laboratoire)

[controle_derive.py](controle_derive.py) valide les lignes contre le contrat, puis compare la distribution actuelle à celle qui a servi à entraîner `model_v1` (PSI + test de Kolmogorov-Smirnov). Il peut aussi collecter la télémétrie réelle depuis Prometheus (`--collecte N`). Tests : [test_derive.py](test_derive.py), **42 tests `pytest`** ; en cassant volontairement le code à 8 endroits sur une copie, chaque erreur fait échouer au moins un test (deux lacunes de couverture trouvées par cette méthode ont été comblées par des tests supplémentaires).

### 8.1 Résultat : le modèle ne ressemble pas au laboratoire

25 mesures réelles (`telemetry_reelle.csv`), collectées pendant un trafic normal d'un paiement par seconde :

| Variable | Entraînement (plage, médiane) | Laboratoire réel (plage, médiane) | KS | Verdict |
|---|---|---|---|---|
| `cpu` (%) | 20,3 à 50,0 (35,7) | 1,8 à 2,7 (**2,3**) | 1,0 | **dérive significative** |
| `latency_ms` | 80 à 200 (135) | 48,6 à 69,4 (**49,8**) | 1,0 | **dérive significative** |
| `error_rate` | 0 à 0,02 (0,011) | 0 à 0 (**0**) | 1,0 | **dérive significative** |

Un KS de 1,0 signifie que **les deux distributions ne se recouvrent pas du tout** : aucune valeur réelle n'entre dans la plage d'entraînement. Le PSI vaut 6,1 pour les trois variables ; cette égalité n'est pas une égalité de gravité, c'est la **saturation** du PSI quand il n'y a aucun recouvrement. Il ne faut pas comparer ces trois valeurs entre elles.

**Lien avec le TP 7** : cela explique pourquoi le modèle entraîné sur la télémétrie synthétique classait comme « anomalie » des états parfaitement sains du laboratoire. Ce n'est pas un défaut de l'algorithme : ses données d'entraînement décrivaient un autre système. C'est aussi pourquoi le TP 7 utilise une référence mesurée sur le laboratoire sain.

### 8.2 Une première version du contrôle déclenchait de fausses alertes

Le **contrôle négatif** (160 lignes de référence contre 40 lignes de la *même* loi) a révélé un défaut de ma première méthode : le PSI à 10 classes sortait à 0,23 et 0,25 et criait à la dérive. Cause : le PSI est biaisé vers le haut sur petit échantillon, d'environ (classes − 1) × (1/N_réf + 1/N_actuel), soit ≈ 0,28 ici, **même sans aucune dérive**.

| Méthode | Fausses alertes sur données sans dérive (même loi) |
|---|---|
| PSI seul, 10 classes (première version) | **188 sur 200** (94 %) ; 942 sur 1 000 |
| PSI à classes adaptées + garde-fou KS (version finale) | **7 sur 200** ; 19 sur 1 000 (**1,9 %**) |

La correction : un nombre de classes proportionnel à la taille de l'échantillon (3 à 10), et une dérive « significative » n'est retenue que si le PSI dépasse le seuil **et** si le test KS est significatif (α = 1 %) ; sinon le verdict est « incertaine ». Sans ce garde-fou, un contrôle de dérive est un détecteur qui alerte presque toujours, donc inutilisable.

### 8.3 Limites

- **25 mesures d'une seule session** de 50 s, donc fortement corrélées entre elles ; ce n'est pas un échantillon indépendant. La conclusion (aucun recouvrement) reste robuste, car l'écart est énorme, mais une mesure plus fine de dérive demanderait des jours de données.
- La **référence est synthétique** : constater une dérive entre données inventées et mesures réelles n'a rien de surprenant. Ce que le contrôle apporte, c'est la **méthode réutilisable** et une preuve chiffrée, pas une découverte.
- Les seuils de PSI (0,1 et 0,25) sont une **convention usuelle**, pas une loi. Les 1,9 % de fausses alertes sont mesurés sur une loi uniforme synthétique ; sur des données réelles, ils peuvent différer.
- Rate calculé sur une fenêtre de 30 s (et non 1 min comme dans les tableaux de bord du TP 2) pour pouvoir échantillonner toutes les quelques secondes.
- Un contrôle de dérive ne dit pas **quoi faire** : un humain décide de réentraîner, de recalibrer les seuils ou de ne rien changer.

### 8.4 Reproduire

```powershell
cd Groupe_AfriOps\06_Machine_Learning
python controle_derive.py --collecte 25 --intervalle 1.5    # avec du trafic : docker compose exec -T payment python traffic.py
python controle_derive.py --actuel telemetry_reelle.csv     # rejoue sur un fichier
python -m pytest test_derive.py -q
```

Le code retour est 1 si une dérive significative est détectée, ce qui permet de l'utiliser dans une chaîne automatisée.
