# Ground Truth

Application RAG qui répond aux questions à partir de documents PDF et Markdown. Chaque compagnie dispose de ses propres documents et d'une clé API distincte. L'interface web, l'API et les services de stockage sont lancés avec Docker Compose.

## Prérequis

- Docker Desktop avec Docker Compose
- Environ 8 Go de RAM et 10 Go d'espace disque pour les services et les modèles Ollama

## Démarrer l'application

Depuis le dossier du projet :

```powershell
docker compose up -d --build
docker compose exec ollama ollama pull bge-m3
docker compose exec ollama ollama pull qwen2.5:3b
```

Le premier téléchargement des modèles peut prendre plusieurs minutes. L'application essaie d'indexer les documents toutes les 15 secondes. Vérifiez la progression avec :

```powershell
docker compose logs -f api
```

Quand les documents apparaissent avec le message `indexe:`, ouvrez **http://localhost:8081**. Le port `8081` est utilisé sur l'ordinateur pour éviter un conflit avec d'autres applications qui utilisent déjà le port `8000`.

Pour vérifier que les services sont démarrés :

```powershell
docker compose ps
```

### Interface web

Saisissez la clé de la compagnie puis cliquez sur **Ouvrir**. Posez une question dans la zone centrale; les passages sources s'affichent à droite. Vous pouvez aussi ajouter, remplacer ou supprimer des fichiers dans la colonne Documents.

Clés de démonstration définies dans `docker-compose.yml` :

| Clé | Compagnie |
| --- | --- |
| `key-a` | `airline_a` |
| `key-b` | `airline_b` |

![Capture d’écran de l’interface Ground Truth](docs/interface.png)

### Documents

- Formats acceptés : `.pdf` et `.md`, jusqu'à 10 Mo par fichier.
- Les fichiers sont indexés dans la compagnie associée à la clé utilisée lors de l'envoi.
- L'indexation et la prise en compte des suppressions peuvent prendre jusqu'à environ 15 secondes.
- Remplacer un fichier de même nom crée une nouvelle version. L'historique des versions reste dans la base, mais seule la version active est utilisée pour répondre.
- Les PDF scannés sans couche de texte ne sont pas lus : aucun OCR n'est configuré.

Les fichiers d'exemple sont dans `data/airline_a/` et `data/airline_b/`. Vous pouvez aussi y déposer directement des fichiers; ils seront synchronisés automatiquement.

## API

La documentation interactive de l'API est disponible sur **http://localhost:8081/docs**. Les routes de données nécessitent l'en-tête `X-API-Key`.

Exemple PowerShell pour poser une question :

```powershell
$body = @{ question = "Quel poids en soute est autorisé en économique ?" } | ConvertTo-Json
Invoke-RestMethod -Uri "http://localhost:8081/ask" -Method Post `
  -Headers @{ "X-API-Key" = "key-a" } `
  -ContentType "application/json" -Body $body
```

Routes disponibles :

| Méthode | Route | Fonction |
| --- | --- | --- |
| `POST` | `/ask` | Répond à une question avec les sources |
| `GET` | `/documents` | Liste les documents de la compagnie |
| `PUT` | `/documents/{nom}` | Ajoute ou remplace un fichier PDF ou Markdown |
| `DELETE` | `/documents/{nom}` | Supprime un document |
| `GET` | `/documents/{nom}/versions` | Liste les versions d'un document |
| `GET` | `/history` | Affiche les 50 dernières réponses de la compagnie |

## Configuration

La configuration Docker Compose par défaut utilise :

- `BACKEND=pgvector` : stockage principal des vecteurs; `qdrant` et `chroma` sont également pris en charge.
- `SEARCH=hybrid` : recherche hybride; les options sont `vector` et `keyword`.
- PostgreSQL avec pgvector, Qdrant et ChromaDB sont démarrés par Compose.
- Ollama sert `bge-m3` pour les embeddings et `qwen2.5:3b` pour la génération.

Les variables `DSN`, `OLLAMA`, `EMBED` et `LLM` permettent de configurer les services et les modèles. Les clés des compagnies se configurent avec `API_KEYS`, au format `clé:tenant,clé:tenant`.

Le code prévoit aussi un fournisseur de génération optionnel AWS Bedrock (`LLM_PROVIDER=bedrock` et `BEDROCK_MODEL_ID`). L'image Docker fournie n'installe pas `boto3` par défaut : il faut l'ajouter à l'image et configurer les identifiants AWS avant d'activer cette option. Les embeddings restent servis par Ollama.

## Tests et évaluation

Après le démarrage des services, lancez les tests automatisés :

```powershell
docker compose exec api python -m pytest tests -q
```

Les tests vérifient l'isolation des données entre compagnies avec les trois bases vectorielles et les méthodes de recherche, ainsi que l'authentification des routes. Dernière exécution : **11 tests réussis**. Un avertissement de dépréciation Starlette/httpx peut s'afficher; il ne fait pas échouer les tests.

Pour évaluer la recherche et la génération des réponses :

```powershell
docker compose exec api python -m app.evaluate
```

Le script utilise les cas de `tests/questions.json`, mesure `Recall@4`, `MRR` et la latence des différentes combinaisons de bases et de recherche. Il évalue aussi la justesse des réponses, leur fidélité aux extraits avec un juge LLM, et la capacité à refuser les questions sans réponse. Les détails de chaque cas sont écrits dans `tests/results.json`.

Résultats observés lors d'une exécution (les latences varient selon la machine et la charge) :

| Base | Méthode | Recall@4 | MRR | Latence moyenne |
| --- | --- | ---: | ---: | ---: |
| pgvector | vector | 1.00 | 1.00 | 8.8 ms |
| qdrant | vector | 1.00 | 1.00 | 107.1 ms |
| chroma | vector | 1.00 | 1.00 | 107.7 ms |
| pgvector | keyword | 1.00 | 1.00 | 5.7 ms |
| pgvector | hybrid | 1.00 | 1.00 | 1.9 ms |
| qdrant | hybrid | 1.00 | 1.00 | 18.3 ms |
| chroma | hybrid | 1.00 | 1.00 | 15.6 ms |

Sur les mêmes cas, la justesse des réponses était de **0.67 (4/6)**, la fidélité jugée par le modèle de **0.75 (3/4)**, les refus corrects de **1.00 (3/3)** et les refus à tort de **0.33 (2/6)**. Ces scores dépendent du modèle et du contenu indexé; vérifiez la cohérence des documents lorsque les sources se contredisent.

## Arrêter

```powershell
docker compose down
```

Les volumes Docker ne sont pas supprimés par cette commande. Les données des documents restent dans `data/`.

## Sécurité

Les clés `key-a` et `key-b` sont des clés de démonstration, à remplacer avant tout usage réel. L'API est publiée uniquement sur `127.0.0.1` et n'est pas configurée pour un déploiement public : aucun HTTPS ni gestion de comptes n'est fourni.
