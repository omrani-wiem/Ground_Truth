"""Compare bases et methodes (hit@4, MRR, latence), puis note la qualite des reponses."""
import json, pathlib, time
from . import core, rag

cases = json.loads(pathlib.Path("tests/questions.json").read_text(encoding="utf-8"))
vectors = core.embed([c["question"] for c in cases])
configs = [(b, "vector") for b in ("pgvector", "qdrant", "chroma")] + [("pgvector", "keyword"), ("pgvector", "hybrid")]

with core.connect() as conn:
    print("| base | methode | hit@4 | MRR | ms |\n|---|---|---|---|---|")
    for backend, method in configs:
        hits = mrr = ms = 0
        for c, v in zip(cases, vectors):
            start = time.perf_counter()
            res = rag.retrieve(conn, c["tenant"], c["question"], v, backend, method)
            ms += (time.perf_counter() - start) * 1000
            rank = next((n for n, p in enumerate(res, 1) if p["document"] == c["document"]), 0)
            hits += bool(rank)
            mrr += 1 / rank if rank else 0
        n = len(cases)
        print(f"| {backend} | {method} | {hits/n:.2f} | {mrr/n:.2f} | {ms/n:.1f} |")

    ok = cited = 0
    for c, v in zip(cases, vectors):
        passages = rag.retrieve(conn, c["tenant"], c["question"], v, "pgvector", "hybrid")
        text = rag.answer(c["question"], passages)
        ok += c["expected"].lower() in text.lower()
        cited += any(f"[{i}]" in text for i in range(1, len(passages) + 1))
    print(f"\nReponses correctes: {ok}/{len(cases)} - avec citation: {cited}/{len(cases)}")
