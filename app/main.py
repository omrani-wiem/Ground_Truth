import os, threading, time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from psycopg.types.json import Json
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
    text = rag.answer(q.question, passages)
    sources = [{"id": n, **p} for n, p in enumerate(passages, 1)]
    with core.connect() as conn:  # trace la version utilisee par chaque reponse
        conn.execute("INSERT INTO answers(tenant,question,answer,sources) VALUES(%s,%s,%s,%s)",
                     (tenant, q.question, text, Json(sources)))
    return {"answer": text, "sources": sources}


# ---------- interface web et gestion des documents ----------
import pathlib
from fastapi import Depends, Request
from fastapi.responses import FileResponse

def current_tenant(x_api_key: str = Header()):
    if x_api_key not in KEYS:
        raise HTTPException(401, "Clé API invalide")
    return KEYS[x_api_key]

def safe_path(tenant, name):
    if pathlib.Path(name).name != name or pathlib.Path(name).suffix.lower() not in (".pdf", ".md"):
        raise HTTPException(400, "Seuls les fichiers .pdf et .md sont acceptés")
    return ingest.DATA / tenant / name

@app.get("/")
def home():
    return FileResponse(pathlib.Path(__file__).parent / "static" / "index.html")

@app.get("/documents")
def documents(tenant: str = Depends(current_tenant)):
    with core.connect() as conn:
        versions = dict(conn.execute("SELECT name,version FROM documents WHERE tenant=%s AND active", (tenant,)).fetchall())
    files = sorted(p.name for p in (ingest.DATA / tenant).glob("*") if p.suffix.lower() in (".pdf", ".md"))
    return {"company": tenant, "documents": [{"name": n, "version": versions.get(n)} for n in files]}

@app.put("/documents/{name}")
async def upload(name: str, request: Request, tenant: str = Depends(current_tenant)):
    path = safe_path(tenant, name)
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > 10_000_000:
            raise HTTPException(413, "Fichier trop grand (10 Mo maximum)")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(body)
    tmp.replace(path)
    return {"ok": True}

@app.delete("/documents/{name}")
def remove(name: str, tenant: str = Depends(current_tenant)):
    safe_path(tenant, name).unlink(missing_ok=True)
    return {"ok": True}

@app.get("/documents/{name}/versions")
def versions(name: str, tenant: str = Depends(current_tenant)):
    with core.connect() as conn:
        rows = conn.execute("SELECT version,active,created,hash FROM documents WHERE tenant=%s AND name=%s "
                            "ORDER BY version DESC", (tenant, name)).fetchall()
    return [dict(zip(("version", "active", "created", "hash"), r)) for r in rows]

@app.get("/history")
def history(tenant: str = Depends(current_tenant)):
    with core.connect() as conn:
        rows = conn.execute("SELECT question,answer,sources,created FROM answers WHERE tenant=%s "
                            "ORDER BY id DESC LIMIT 50", (tenant,)).fetchall()
    return [dict(zip(("question", "answer", "sources", "created"), r)) for r in rows]
