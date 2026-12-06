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
