"""Phase 4: Free, local, zero-LLM retrieval using ChromaDB metadata filters and FastEmbed."""

from pathlib import Path
import re
import chromadb
from fastembed import TextEmbedding

CHROMA_DIR = Path("data/chroma")
COLLECTION_NAME = "placements"
MODEL_NAME = "BAAI/bge-small-en-v1.5"

BRANCH_ALIASES = {
    "CIVIL": ["civil", "cv"],
    "CSE": ["cse", "computer science"],
    "ECE": ["ece", "ec", "electronics and communication"],
    "ISE": ["ise", "information science"],
    "MECHANICAL": ["mechanical", "mech"],
    "MBA": ["mba"],
    "MCA": ["mca"],
    "AI": ["aiml", "ai", "artificial intelligence"],
    "DS": ["ds", "data science"],
    "CSBS": ["csbs"],
    "CSDS": ["csds"],
    "BCA": ["bca"],
}

YEARS = ["2022-23", "2023-24", "2024-25", "2025-26"]


def extract_filters(query: str) -> tuple[str | None, str | None]:
    """Extract canonical department and academic year from a natural-language query."""
    q_lower = query.lower()
    detected_dept = None
    for canonical, aliases in BRANCH_ALIASES.items():
        if any(re.search(rf"\b{re.escape(a)}\b", q_lower) for a in aliases):
            detected_dept = canonical
            break

    detected_year = next((y for y in YEARS if y in q_lower), None)
    return detected_dept, detected_year


def retrieve(query: str, top_k: int = 5) -> dict:
    """Retrieve top-K placement chunks from ChromaDB using metadata filters + semantic search."""
    dept, year = extract_filters(query)
    embedder = TextEmbedding(model_name=MODEL_NAME)
    q_vec = next(embedder.embed([query])).tolist()

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_collection(name=COLLECTION_NAME)

    if dept and year:
        where = {"$and": [{"chunk_type": "atomic"}, {"department": dept}, {"year": year}]}
    elif dept:
        where = {"$and": [{"chunk_type": "atomic"}, {"department": dept}]}
    elif year:
        where = {"$and": [{"chunk_type": "atomic"}, {"year": year}]}
    else:
        where = {"chunk_type": "company_summary"}

    results = collection.query(
        query_embeddings=[q_vec],
        n_results=top_k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    docs = results["documents"][0] if results["documents"] else []
    metas = results["metadatas"][0] if results["metadatas"] else []
    dists = results["distances"][0] if results["distances"] else []

    if not docs:
        msg = "No hiring record for this branch." if dept else "No matching placement records found."
        return {"message": msg, "matches": []}

    matches = [
        {
            "score": round(1.0 - float(dist), 4),
            "document": doc,
            "metadata": meta,
        }
        for doc, meta, dist in zip(docs, metas, dists)
    ]
    return {"message": None, "matches": matches}


if __name__ == "__main__":
    test_questions = [
        "Which companies hired Mechanical students?",
        "Which companies hired from CSE in 2024-25?",
        "Tell me about Tech Mahindra placements",
    ]
    for q in test_questions:
        print(f"\nQuery: {q}")
        out = retrieve(q, top_k=5)
        if out["message"]:
            print(f"  {out['message']}")
        for i, m in enumerate(out["matches"], 1):
            print(f"  {i}. [score={m['score']}] {m['document']}")
