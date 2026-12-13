"""Une compagnie ne doit jamais recuperer les donnees d'une autre."""
import pytest
from fastapi.testclient import TestClient
from app import core, ingest, rag
from app.main import app, KEYS

SECRETS = {"_test_a": "Le code secret du hangar est ALPHA.", "_test_b": "Le code secret du hangar est BRAVO."}

@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    core.init_db()
    with core.connect() as c:
        docs = []
        for tenant, text in SECRETS.items():
            path = tmp_path_factory.mktemp(tenant) / "secret.md"
            path.write_text(text, encoding="utf-8")
            ingest.add(c, tenant, path, "v1", None)
            docs.append(c.execute("SELECT id FROM documents WHERE tenant=%s AND active", (tenant,)).fetchone()[0])
        c.commit()
        yield c
        for doc in docs:
            ingest.retire(c, doc)
            c.execute("DELETE FROM chunks WHERE doc_id=%s", (doc,))
        c.execute("DELETE FROM documents WHERE tenant IN ('_test_a','_test_b')")
        c.commit()

@pytest.mark.parametrize("backend", ["pgvector", "qdrant", "chroma"])
@pytest.mark.parametrize("method", ["vector", "keyword", "hybrid"])
def test_no_cross_tenant(conn, backend, method):
    question = SECRETS["_test_b"]  # A demande exactement le texte de B
    found = rag.retrieve(conn, "_test_a", question, core.embed([question])[0], backend, method)
    assert found, "la compagnie doit retrouver ses propres documents"
    assert all("BRAVO" not in p["text"] for p in found)

def test_api_rejects_bad_key():
    client = TestClient(app)
    for url in ("/documents", "/history"):
        assert client.get(url, headers={"X-API-Key": "faux"}).status_code == 401

def test_api_scopes_to_key():
    client = TestClient(app)
    for key, tenant in KEYS.items():
        assert client.get("/documents", headers={"X-API-Key": key}).json()["company"] == tenant
