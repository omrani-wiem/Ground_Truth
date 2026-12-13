import os, threading, time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from . import core, ingest, rag

KEYS = dict(p.split(":") for p in os.getenv("API_KEYS", "").split(",") if p)

def watch():
    while True:
        try:
            ingest.sync()
        except Exception as e:
            print("synchro:", e)
        time.sleep(15)

@asynccontextmanager
async def lifespan(_):
    core.init_db()
    threading.Thread(target=watch, daemon=True).start()
    yield

app = FastAPI(title="Ground Truth", lifespan=lifespan)

class Question(BaseModel):
    question: str

@app.post("/ask")
def ask(q: Question, x_api_key: str = Header()):
    tenant = KEYS.get(x_api_key)
    if not tenant:
        raise HTTPException(401, "Clé API invalide")
    with core.connect() as conn:
        vector = core.embed([q.question])[0]
        passages = rag.retrieve(conn, tenant, q.question, vector,
                                os.getenv("BACKEND", "pgvector"), os.getenv("SEARCH", "hybrid"))
    return {"answer": rag.answer(q.question, passages),
            "sources": [{"id": n, **p} for n, p in enumerate(passages, 1)]}
