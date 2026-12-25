# Aide-la-navigation-d-un-paquebot-en-M-diterran-e

## Projet RO – Aide à la navigation d'un paquebot (MSC World) – Neo4j

## Contenu
- `data/` : tous les CSV (à copier dans le dossier *import* de Neo4j)
- `MSC_World_dataset.xlsx` : les mêmes données en un classeur Excel (1 feuille par CSV)
- `neo4j/import_neo4j.cypher` : crée le graphe (Ship, Port, Route, Leg, WeatherZone, WeatherPoint, WeatherObs, Regulation, Scenario)
- `scripts/` : `build_data.py` (régénère les CSV), `optimize_scenarios.py` (3 scénarios), `fetch_weather.py` (télécharger plus de météo)

## Statut des données
| Donnée | Statut |
|---|---|
| Ports (profondeurs, taille, abri, pilotage) | **Réel** – NGA World Port Index |
| Météo marine horaire 1–7 déc. 2026 | **Réel** – Open-Meteo Marine |
| Caractéristiques du navire (passagers, équipage, cabines, 23 nœuds, 333/47/77 m, 215 863 GT) | **Réel** – fiche MSC |
| Escales et horaires du circuit | **Réel** – croisière MSC World Europa 7 nuits (fiche revendeur ; à confirmer sur msccroisieres pour une date) |
| Distances | **Calculées** (searoute) |
| Tirant d'eau 8,8 m, charge hôtelière 3,5 t/h, k = 8,75e-4, facteur CO2 GNL 2,75, prix 750 €/t et 80 €/t, vitesse Pelagos 14 kn, marge 10 % | **Hypothèses** à justifier dans le rapport |

## Utilisation
1. Copier `data/*.csv` dans le dossier import de Neo4j, puis exécuter `neo4j/import_neo4j.cypher`.
2. Vérifier avec les requêtes commentées en fin de fichier.
3. `cd scripts && python build_data.py && python optimize_scenarios.py` pour régénérer.

## Ce qui manque encore
- Météo des points **Marseille** et **Civitavecchia** (maille terre : décaler vers 43,20 N / 5,30 E et 42,05 N / 11,65 E).
- Une semaine de **mer agitée** (ex. 1–7 déc. 2025) : la semaine actuelle est calme (vagues max 1,5 m), les scénarios sont presque identiques.
- Confirmer le circuit et la date sur le site MSC ; tirant d'eau réel du navire.
- Déployer le tableau de bord Streamlit et configurer l'accès Neo4j dans les Secrets de l'hébergeur.

## Connexion Neo4j
Voir **NEO4J_GUIDE.md** (installation, import par script Cypher ou par `scripts/load_to_neo4j.py`, vérification, erreurs fréquentes).

## Tableau de bord (Streamlit)
```
cd dashboard
pip install -r requirements.txt
streamlit run app.py
```
- Le tableau de bord utilise exclusivement Neo4j ; configurez les paramètres secrets avant de le lancer. Les CSV du projet servent à importer ou reconstruire la base, pas de source de secours dans l'application.
- 7 onglets : navire et ports, étapes et distances (modifiables), circuit et météo, contraintes et alertes, scénarios, sensibilité, graphe interactif.
- Tous les paramètres du modèle (charge hôtelière, k, prix, tolérances horaires, vitesse Pelagos, marge de profondeur) sont réglables à gauche.
- Pour obtenir une URL à partager, déployez `dashboard/app.py` sur Streamlit Community Cloud en choisissant une visibilité publique. Configurez `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` et `NEO4J_DATABASE` dans les **Secrets** du déploiement, jamais dans le dépôt. L'application se connectera alors à Neo4j par défaut, sans afficher de formulaire d'identifiants aux visiteurs ; une panne de connexion est signalée au lieu d'afficher un graphe CSV.
- Utilisez une base accessible depuis l'hébergeur (par exemple Neo4j Aura) et un compte Neo4j en lecture seule. Les visiteurs voient le graphe Neo4j sans avoir de compte Neo4j eux-mêmes.
- Tests : configuration manquante et mode Neo4j simulé vérifiés (`dashboard/test_app.py`, `dashboard/test_neo4j_mock.py`). Le test simulé ne remplace pas une vérification de connexion à une base distante.

## Point d'attention sur les distances
`searoute` donne 222 nm pour Marseille → Gênes alors que la ligne droite fait 167 nm (×1,33) : le détour est probablement surestimé. Cette distance fixe la vitesse minimale requise (15,8 kn contre ≈ 13,6 kn pour 190 nm) ; à vérifier, et modifiable dans l'onglet « Étapes & distances ».
