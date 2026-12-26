# Guide : construire le graphe Neo4j et connecter le tableau de bord

## 1. Installer et démarrer Neo4j (version 5.x requise)
1. Installer **Neo4j Desktop** (ou Neo4j Community 5.x), créer une base locale, définir un mot de passe, **démarrer** la base (statut *Running*).
2. Adresse de connexion locale : `bolt://localhost:7687`, utilisateur `neo4j`.
3. Neo4j Aura (cloud) : adresse du type `neo4j+s://xxxx.databases.neo4j.io`, uniquement avec l'option B ci-dessous.

## 2. Importer les données (choisir A **ou** B)
**A. Script Cypher (LOAD CSV)**
1. Neo4j Desktop → votre base → **… → Open folder → Import** : y copier tous les fichiers de `data/`.
2. Ouvrir Neo4j Browser, coller `neo4j/import_neo4j.cypher` et exécuter (bloc par bloc si besoin).

**B. Script Python (recommandé si A échoue, ou avec Aura)**
```
cd scripts
pip install neo4j pandas
python load_to_neo4j.py --uri bolt://localhost:7687 --user neo4j --reset
```
Le script demande le mot de passe sans l'afficher. Pour Aura, remplacez l'URI par `neo4j+s://<instance>.databases.neo4j.io`. `--reset` vide d'abord le graphe de la base ciblée (évite les doublons d'observations météo).

## 3. Vérifier
Dans Neo4j Browser :
```
MATCH (n) RETURN count(n);          // attendu : 1287
MATCH ()-[r]->() RETURN count(r);   // attendu : 1347
CALL db.schema.visualization();     // schéma du graphe
```

## 4. Lancer le tableau de bord connecté à Neo4j
```
cd dashboard
pip install -r requirements.txt
streamlit run app.py
```
Le dashboard utilise exclusivement Neo4j. En local, configurer `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` et `NEO4J_DATABASE` dans `dashboard/.streamlit/secrets.toml`.
Pour un dashboard public, configurer les mêmes paramètres dans les **Secrets** de l'hébergeur Streamlit. Ne jamais enregistrer ces secrets dans le dépôt. Si les paramètres sont présents, le dashboard ouvre directement Neo4j et ne demande aucun identifiant au visiteur. Utiliser une base accessible depuis l'hébergeur et un compte en lecture seule.
Après ajout des points de trace `Waypoint`, réimporter la base avec le script Python et `--reset` pour obtenir 1287 nœuds et 1347 relations.
Pour obtenir l'URL : déployer `dashboard/app.py` sur Streamlit Community Cloud, choisir une visibilité publique et ajouter ces valeurs dans les paramètres **Secrets** du déploiement :
```toml
NEO4J_URI = "neo4j+s://<instance>.databases.neo4j.io"
NEO4J_USER = "dashboard_reader"
NEO4J_PASSWORD = "<mot-de-passe-du-compte-lecture-seule>"
NEO4J_DATABASE = "neo4j"
```
- Onglet **7 · Graphe interactif** : le graphe est lu directement dans Neo4j (filtrer par type, centrer sur un nœud).
- Onglet **4** : contraintes par étape calculées par la requête Cypher dans Neo4j.

## 5. Erreurs fréquentes
| Message | Cause / solution |
|---|---|
| `Couldn't load the external resource at file:/.../ports.csv` | Les CSV ne sont pas dans le dossier *import* : les copier, ou utiliser l'option B |
| `Unauthorized` / `authentication failure` | Mauvais mot de passe (le premier mot de passe `neo4j` doit être changé à la 1re connexion) |
| `Unable to retrieve routing information` / `ServiceUnavailable` | Utiliser `bolt://localhost:7687` (pas `neo4j://`) en local ; base non démarrée |
| `Invalid input ... REQUIRE` (contraintes) | Neo4j 4.x : installer la version 5.x |
| Onglet 7 : des ❌ | Import incomplet ou lancé deux fois : relancer l'option B avec `--reset` |
| Connexion Neo4j impossible dans le dashboard public | Vérifier les Secrets du déploiement, l'URI et l'accès réseau de l'hébergeur à la base |
