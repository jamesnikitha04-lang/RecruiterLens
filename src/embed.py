"""Phase 3: Embed placement chunks with FastEmbed (BGE-small) and persist in ChromaDB."""

import json
from pathlib import Path
import chromadb
from fastembed import TextEmbedding

CHUNKS_PATH = Path("data/processed/chunks.json")
CHROMA_DIR = Path("data/chroma")
COLLECTION_NAME = "placements"
MODEL_NAME = "BAAI/bge-small-en-v1.5"


def embed_and_store() -> None:
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    texts = [c["text"] for c in chunks]
    ids = [c["id"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    embedder = TextEmbedding(model_name=MODEL_NAME)
    embeddings = [vec.tolist() for vec in embedder.embed(texts)]

    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_or_create_collection(name=COLLECTION_NAME)

    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=texts,
        metadatas=metadatas,
    )

    print(f"Stored {collection.count()} chunks in {CHROMA_DIR} (collection='{COLLECTION_NAME}').")

    # Quick similarity search test
    query = "Which companies hired CSE students?"
    q_vec = next(embedder.embed([query])).tolist()
    results = collection.query(query_embeddings=[q_vec], n_results=3)
    print(f"Test query: {query}")
    for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
        print(f"- {doc} | meta={meta}")


if __name__ == "__main__":
    embed_and_store()
