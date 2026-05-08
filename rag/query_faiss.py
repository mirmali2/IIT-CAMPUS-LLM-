from __future__ import annotations

import json
from pathlib import Path

import faiss
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).resolve().parents[1]
INDEX_PATH = BASE_DIR / "data" / "rag" / "section_chunks.index"
META_PATH = BASE_DIR / "data" / "rag" / "section_chunks_meta.json"


def main():
    user_query = input("Enter your question: ").strip()

    query = (
        f"{user_query} admission requirements application checklist "
        f"required documents test scores transcripts letters of recommendation "
        f"English proficiency deadline"
    )

    top_k = 5
    search_k = 20 

    if not user_query:
        print("Please enter a valid question.")
        return

    index = faiss.read_index(str(INDEX_PATH))

    with open(META_PATH, "r", encoding="utf-8") as f:
        metadata = json.load(f)

    model = SentenceTransformer("all-MiniLM-L6-v2")
    query_vec = model.encode([query], convert_to_numpy=True).astype("float32")
    faiss.normalize_L2(query_vec)

    scores, indices = index.search(query_vec, search_k)

    seen_texts = set()
    unique_results = []

    for score, idx in zip(scores[0], indices[0]):
        if idx < 0 or idx >= len(metadata):
            continue

        item = metadata[idx]
        text = item.get("text", "").strip()

        if not text:
            continue

        if text in seen_texts:
            continue

        seen_texts.add(text)
        unique_results.append((score, item))

        if len(unique_results) == top_k:
            break

    print(f"\nQuery: {user_query}\n")

    if not unique_results:
        print("No results found.")
        return

    for rank, (score, item) in enumerate(unique_results, start=1):
        print(f"Result {rank}")
        print(f"Score  : {score:.4f}")
        print(f"Source : {item.get('source', 'N/A')}")
        print(f"Text   : {item.get('text', '')[:500]}")
        print("-" * 80)


if __name__ == "__main__":
    main()
