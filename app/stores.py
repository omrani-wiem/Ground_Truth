"""Trois bases vectorielles avec la meme interface. Le filtre par compagnie est obligatoire."""
from functools import lru_cache
from qdrant_client import QdrantClient, models as qm
import chromadb

@lru_cache
def qdrant():
    q = QdrantClient(url="http://qdrant:6333")
    if not q.collection_exists("chunks"):
        q.create_collection("chunks", vectors_config=qm.VectorParams(size=1024, distance=qm.Distance.COSINE))
    return q

@lru_cache
def chroma():
    client = chromadb.HttpClient(host="chroma", port=8000)
    return client.get_or_create_collection("chunks", metadata={"hnsw:space": "cosine"})

def upsert(ids, vectors, tenant):
    # pgvector est deja rempli par l'INSERT dans la table chunks
    qdrant().upsert("chunks", [qm.PointStruct(id=i, vector=v.tolist(), payload={"tenant": tenant})
                               for i, v in zip(ids, vectors)])
    chroma().upsert(ids=[str(i) for i in ids], embeddings=[v.tolist() for v in vectors],
                    metadatas=[{"tenant": tenant}] * len(ids))

def delete(ids):
    if ids:
        qdrant().delete("chunks", points_selector=qm.PointIdsList(points=ids))
        chroma().delete(ids=[str(i) for i in ids])

def search(backend, conn, tenant, vector, k):
    if backend == "qdrant":
        flt = qm.Filter(must=[qm.FieldCondition(key="tenant", match=qm.MatchValue(value=tenant))])
        return [p.id for p in qdrant().query_points("chunks", query=vector.tolist(), query_filter=flt, limit=k).points]
    if backend == "chroma":
        res = chroma().query(query_embeddings=[vector.tolist()], n_results=k, where={"tenant": tenant})
        return [int(i) for i in res["ids"][0]]
    rows = conn.execute("SELECT c.id FROM chunks c JOIN documents d ON d.id=c.doc_id WHERE c.tenant=%s AND d.active "
                        "ORDER BY c.embedding <=> %s LIMIT %s", (tenant, vector, k))
    return [r[0] for r in rows]
