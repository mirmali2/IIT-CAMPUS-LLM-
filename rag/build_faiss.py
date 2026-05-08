from __future__ import annotations

import json
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).resolve().parents[1]
CHUNKS_PATH = BASE_DIR / "data" / "chunks" / "section_chunks.json"
INDEX_DIR = BASE_DIR / "data" / "rag"
INDEX_DIR.mkdir(parents=True, exist_ok=True)

INDEX_PATH = INDEX_DIR / "section_chunks.index"
META_PATH = INDEX_DIR / "section_chunks_meta.json"


def load_chunks(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_embed_text(chunk: dict) -> str:
    """
    Prepend department, level, and title to the chunk text so the embedding
    captures program context alongside the content.
    """
    parts = []
    dept = chunk.get("department", "")
    level = chunk.get("level", "")
    title = chunk.get("title", "").strip()
    text = chunk.get("text", "").strip()

    if dept and dept != "general":
        parts.append(dept.replace("_", " "))
    if level and level != "general":
        parts.append(level)
    if title:
        parts.append(title)
    if text:
        parts.append(text)

    return " | ".join(parts) if parts else text


def main():
    print(f"Loading chunks from: {CHUNKS_PATH}")
    chunks = load_chunks(CHUNKS_PATH)

    usable = [c for c in chunks if c.get("text", "").strip()]
    embed_texts = [build_embed_text(c) for c in usable]

    print(f"Usable chunks: {len(usable)}")

    model = SentenceTransformer("all-MiniLM-L6-v2")
    embeddings = model.encode(embed_texts, show_progress_bar=True, convert_to_numpy=True)

    embeddings = embeddings.astype("float32")
    faiss.normalize_L2(embeddings)

    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)

    faiss.write_index(index, str(INDEX_PATH))

    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(usable, f, indent=2, ensure_ascii=False)

    print("\nFAISS build complete:")
    print(f"Vectors stored : {index.ntotal}")
    print(f"Index path     : {INDEX_PATH}")
    print(f"Metadata path  : {META_PATH}")


if __name__ == "__main__":
    main()
