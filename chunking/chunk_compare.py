from __future__ import annotations

import json
from pathlib import Path
from typing import List, Dict

BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_PATH = BASE_DIR / "data" / "processed" / "seed_pages_clean.json"
OUTPUT_DIR = BASE_DIR / "data" / "chunks"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def load_data() -> List[Dict]:
    with open(INPUT_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def make_chunk_meta(doc: Dict, text: str) -> Dict:
    """Build a metadata-rich chunk record from a doc and its text."""
    return {
        "text": text,
        "source": doc["url"],
        "title": doc.get("title", ""),
        "doc_type": doc.get("doc_type", "general"),
        "department": doc.get("department", "general"),
        "level": doc.get("level", "general"),
        "category": doc.get("category", ""),
        "source_type": doc.get("source_type", ""),
    }

def fixed_chunking(text: str, chunk_size: int = 300) -> List[str]:
    words = text.split()
    return [
        " ".join(words[i:i + chunk_size])
        for i in range(0, len(words), chunk_size)
    ]

def section_chunking(text: str, target_words: int = 200) -> List[str]:
    sentences = text.split(". ")
    chunks = []
    current_chunk = ""

    for sentence in sentences:
        if len(current_chunk.split()) < target_words:
            current_chunk += sentence + ". "
        else:
            chunks.append(current_chunk.strip())
            current_chunk = sentence + ". "

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks

def heading_chunking(text: str) -> List[str]:
    lines = text.split("\n")
    chunks = []
    current_chunk = ""

    for line in lines:
        line = line.strip()
        if len(line) < 5:
            continue
        if len(line.split()) < 8:
            if current_chunk:
                chunks.append(current_chunk.strip())
            current_chunk = line + " "
        else:
            current_chunk += line + " "

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks

def process():
    data = load_data()

    fixed_all: List[Dict] = []
    section_all: List[Dict] = []
    heading_all: List[Dict] = []

    for doc in data:
        content = doc["content"]

        for chunk_text in fixed_chunking(content):
            fixed_all.append(make_chunk_meta(doc, chunk_text))

        for chunk_text in section_chunking(content):
            section_all.append(make_chunk_meta(doc, chunk_text))

        for chunk_text in heading_chunking(content):
            heading_all.append(make_chunk_meta(doc, chunk_text))

    with open(OUTPUT_DIR / "fixed_chunks.json", "w", encoding="utf-8") as f:
        json.dump(fixed_all, f, indent=2, ensure_ascii=False)

    with open(OUTPUT_DIR / "section_chunks.json", "w", encoding="utf-8") as f:
        json.dump(section_all, f, indent=2, ensure_ascii=False)

    with open(OUTPUT_DIR / "heading_chunks.json", "w", encoding="utf-8") as f:
        json.dump(heading_all, f, indent=2, ensure_ascii=False)

    print("\nChunking complete:")
    print(f"Fixed chunks   : {len(fixed_all)}")
    print(f"Section chunks : {len(section_all)}")
    print(f"Heading chunks : {len(heading_all)}")

    if section_all:
        print("\nSample section chunk:")
        sample = section_all[0]
        for k, v in sample.items():
            val = v[:120] if isinstance(v, str) else v
            print(f"  {k}: {val}")


if __name__ == "__main__":
    process()
