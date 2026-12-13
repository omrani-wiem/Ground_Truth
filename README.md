# Ground Truth (version gratuite)

Service RAG partagé : réponses citées à partir de documents PDF/Markdown, privés par compagnie.
Prérequis : Docker, environ 8 Go de RAM et 10 Go de disque.

## Lancer
    docker compose up -d --build
    docker compose exec ollama ollama pull bge-m3
    docker compose exec ollama ollama pull qwen2.5:3b

Attendre `indexe:` dans `docker compose logs -f api`, puis ouvrir http://localhost:8000/docs

    curl -X POST localhost:8000/ask -H "X-API-Key: key-a" -H "Content-Type: application/json" -d '{"question":"Quel poids en soute ?"}'

## Évaluer
    docker compose exec api python -m app.evaluate

## Architecture
data/<compagnie>/ -> synchro (15 s, versions) -> découpage -> bge-m3 -> pgvector + Qdrant + ChromaDB
/ask -> clé API -> recherche filtrée par compagnie (vecteur, mots-clés ou hybride) -> qwen2.5 -> réponse citée

Choix : variables BACKEND (pgvector, qdrant, chroma) et SEARCH (vector, keyword, hybrid).
Versions : l'historique (hash, date, numéro) est conservé, seul le texte de la version active est cherchable.

## Équivalences
Amazon Bedrock -> Ollama (local). Déploiement AWS -> Docker Compose.

## Limites et feuille de route
- Clés d'exemple : à changer avant tout usage réel ; ajouter HTTPS.
- PDF scannés non lus (ajouter un OCR).
- Ajouter beaucoup plus de questions de test : 2 ne permettent pas de choisir une base.
- Ajouter un reranker et une interface de chat.
