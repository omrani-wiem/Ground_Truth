import os, time
from functools import lru_cache
import httpx, numpy as np, psycopg
from pgvector.psycopg import register_vector

DSN = os.getenv("DSN", "postgresql://postgres:rag@db/rag")
OLLAMA = os.getenv("OLLAMA", "http://ollama:11434")
LLM = os.getenv("LLM", "qwen2.5:3b")
EMBED = os.getenv("EMBED", "bge-m3")  # multilingue, 1024 dimensions

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
  id serial PRIMARY KEY, tenant text, name text, hash text, version int,
  active boolean DEFAULT true, created timestamptz DEFAULT now());
CREATE TABLE IF NOT EXISTS chunks(
  id serial PRIMARY KEY, doc_id int REFERENCES documents(id), tenant text,
  page int, content text, embedding vector(1024));
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON documents(tenant,name) WHERE active;
CREATE TABLE IF NOT EXISTS answers(
  id serial PRIMARY KEY, tenant text NOT NULL, question text, answer text, sources jsonb,
  created timestamptz DEFAULT now());
"""

def init_db():
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("CREATE EXTENSION IF NOT EXISTS vector")
        c.execute(SCHEMA)

def connect():
    c = psycopg.connect(DSN)
    register_vector(c)
    return c

def embed(texts):
    r = httpx.post(f"{OLLAMA}/api/embed", json={"model": EMBED, "input": texts}, timeout=600)
    r.raise_for_status()
    return [np.array(v, dtype=np.float32) for v in r.json()["embeddings"]]

def generate(prompt):
    """Ollama par defaut. LLM_PROVIDER=bedrock : extension optionnelle, payante."""
    if os.getenv("LLM_PROVIDER", "ollama") == "bedrock":
        import boto3
        r = boto3.client("bedrock-runtime").converse(
            modelId=os.environ["BEDROCK_MODEL_ID"],
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"temperature": 0})
        return "".join(b.get("text", "") for b in r["output"]["message"]["content"]).strip()
    r = httpx.post(f"{OLLAMA}/api/generate", timeout=600, json={
        "model": LLM, "prompt": prompt, "stream": False, "options": {"temperature": 0}})
    r.raise_for_status()
    return r.json()["response"].strip()
