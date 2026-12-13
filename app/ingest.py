"""Synchronise data/<compagnie>/*.pdf|*.md : ajout, mise a jour (versions), suppression."""
import hashlib, pathlib
from pypdf import PdfReader
from . import core, stores

DATA = pathlib.Path("data")

def split(text, size=900, overlap=150):
    text = " ".join(text.split())
    out, start = [], 0
    while start < len(text):
        out.append(text[start:start + size])
        if start + size >= len(text):
            break
        start += size - overlap
    return out

def read(path):
    if path.suffix.lower() == ".pdf":
        return [(n, p.extract_text() or "") for n, p in enumerate(PdfReader(path).pages, 1)]
    return [(1, path.read_text(encoding="utf-8"))]

def retire(conn, doc_id):
    ids = [r[0] for r in conn.execute("SELECT id FROM chunks WHERE doc_id=%s", (doc_id,))]
    conn.execute("UPDATE documents SET active=false WHERE id=%s", (doc_id,))
    stores.delete(ids)

def add(conn, tenant, path, digest, old):
    pieces = [(page, c) for page, text in read(path) for c in split(text)]
    version = conn.execute("SELECT coalesce(max(version),0)+1 FROM documents WHERE tenant=%s AND name=%s",
                           (tenant, path.name)).fetchone()[0]
    vectors = []
    for i in range(0, len(pieces), 16):
        vectors += core.embed([c for _, c in pieces[i:i + 16]])
    if old:
        retire(conn, old)
    doc = conn.execute("INSERT INTO documents(tenant,name,hash,version) VALUES(%s,%s,%s,%s) RETURNING id",
                       (tenant, path.name, digest, version)).fetchone()[0]
    ids = [conn.execute("INSERT INTO chunks(doc_id,tenant,page,content,embedding) VALUES(%s,%s,%s,%s,%s) RETURNING id",
                        (doc, tenant, page, c, v)).fetchone()[0] for (page, c), v in zip(pieces, vectors)]
    if ids:
        stores.upsert(ids, vectors, tenant)

def sync():
    with core.connect() as conn:
        known = {(t, n): (i, h) for i, t, n, h in
                 conn.execute("SELECT id,tenant,name,hash FROM documents WHERE active")
                 if not t.startswith("_")}
        conn.commit()
        seen = set()
        for path in DATA.glob("*/*"):
            if path.parent.name.startswith("_") or path.suffix.lower() not in (".pdf", ".md"):
                continue
            key = (path.parent.name, path.name)
            seen.add(key)
            try:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                old = known.get(key)
                if not old or old[1] != digest:
                    with conn.transaction():
                        add(conn, key[0], path, digest, old and old[0])
                    conn.commit()
                    print("indexe:", *key)
            except Exception as e:
                conn.rollback()
                print("erreur:", path, e)
        for key, (doc_id, _) in known.items():
            if key not in seen:
                retire(conn, doc_id)
                conn.commit()
                print("supprime:", *key)
