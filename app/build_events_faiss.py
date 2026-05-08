import sys
import os
import json
from pathlib import Path
import faiss
from sentence_transformers import SentenceTransformer

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
sys.path.append(os.path.dirname(__file__))
from db import get_connection

BASE_DIR = Path(__file__).resolve().parents[1]
INDEX_DIR = BASE_DIR / "data" / "rag"
INDEX_DIR.mkdir(parents=True, exist_ok=True)
INDEX_PATH = INDEX_DIR / "events.index"
META_PATH = INDEX_DIR / "events_meta.json"

def fetch_events_from_db():
    query = "SELECT title, start_date, start_time, location, event_url, description FROM campus_events"
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query)
        return cursor.fetchall()

def build_embed_text(item: dict) -> str:
    return f"Event: {item['title']} | Date: {item.get('start_date', '')} {item.get('start_time', '')} | Location: {item.get('location', '')} | Description: {item.get('text', '')}"

def main():
    events_raw = fetch_events_from_db()
    
    metadata = []
    for row in events_raw:
        title, start_date, start_time, location, event_url, description = row
        metadata.append({
            "title": title,
            "department": "general",
            "level": "general",
            "source_type": "event",
            "doc_type": "event",
            "source": event_url or "https://312.iit.edu/events",
            "text": description or "",
            "start_date": start_date,
            "start_time": start_time,
            "location": location
        })
        
    print(f"Loaded {len(metadata)} events from SQLite.")
    if not metadata:
        return
    
    embed_texts = [build_embed_text(c) for c in metadata]
    model = SentenceTransformer("all-MiniLM-L6-v2")
    embeddings = model.encode(embed_texts, show_progress_bar=True, convert_to_numpy=True)
    embeddings = embeddings.astype("float32")
    faiss.normalize_L2(embeddings)
    
    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    faiss.write_index(index, str(INDEX_PATH))
    
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
        
    print(f"Events FAISS build complete: {INDEX_PATH}")

if __name__ == "__main__":
    main()
