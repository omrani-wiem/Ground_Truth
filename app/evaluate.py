"""Recherche : Recall@K, MRR, latence. Reponses : exactitude, fidelite, refus."""
import json, pathlib, time
from . import core, rag

K = 4
cases = json.loads(pathlib.Path("tests/questions.json").read_text(encoding="utf-8"))
vectors = core.embed([c["question"] for c in cases])
configs = [(b, "vector") for b in ("pgvector", "qdrant", "chroma")] + [("pgvector", "keyword")] + \
          [(b, "hybrid") for b in ("pgvector", "qdrant", "chroma")]

def faithful(text, passages):
    context = "\n".join(p["text"] for p in passages)
    verdict = core.generate(f"Extraits :\n{context}\n\nRéponse :\n{text}\n\n"
        "Toutes les affirmations de la réponse sont-elles appuyées par les extraits ? Réponds OUI ou NON.")
    return verdict.strip().upper().startswith("OUI")

def ratio(values):
    return f"{sum(values)/len(values):.2f} (n={len(values)})" if values else "n/a"

with core.connect() as conn:
    print(f"| base | methode | Recall@{K} | MRR | ms |\n|---|---|---|---|---|")
    for backend, method in configs:
        recall, mrr, ms = [], [], []
        for c, v in zip(cases, vectors):
            start = time.perf_counter()
            res = rag.retrieve(conn, c["tenant"], c["question"], v, backend, method, K)
            ms.append((time.perf_counter() - start) * 1000)
            if not c["evidence"]:
                continue
            found = [any(e.lower() in p["text"].lower() for p in res) for e in c["evidence"]]
            recall.append(sum(found) / len(found))
            rank = next((n for n, p in enumerate(res, 1)
                         if any(e.lower() in p["text"].lower() for e in c["evidence"])), 0)
            mrr.append(1 / rank if rank else 0)
        print(f"| {backend} | {method} | {sum(recall)/len(recall):.2f} | {sum(mrr)/len(mrr):.2f} | {sum(ms)/len(ms):.1f} |")

    correct, faith, refused, wrong_refusal, log = [], [], [], [], []
    for c, v in zip(cases, vectors):
        passages = rag.retrieve(conn, c["tenant"], c["question"], v, "pgvector", "hybrid", K)
        text = rag.answer(c["question"], passages)
        no = rag.REFUSAL.rstrip(".").lower() in text.lower()
        if c["evidence"]:
            wrong_refusal.append(no)
            correct.append(c["expected"].lower() in text.lower())
            if not no:
                faith.append(faithful(text, passages))
        else:
            refused.append(no)
        log.append({**c, "answer": text, "passages": passages})

pathlib.Path("tests/results.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
print("\nReponses correctes :", ratio(correct))
print("Fidelite (juge LLM) :", ratio(faith))
print("Refus corrects (info absente) :", ratio(refused))
print("Refus a tort :", ratio(wrong_refusal))
