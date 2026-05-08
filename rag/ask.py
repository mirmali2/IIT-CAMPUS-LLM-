"""
Core RAG engine — retrieval + Claude answer generation.

Supports two retrieval backends:
  1. 'basic'  — FAISS-only (fast, no extra deps)
  2. 'hybrid' — BM25 + FAISS + cross-encoder reranker (higher precision)
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Optional

import faiss
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[1]
INDEX_PATH = BASE_DIR / "data" / "rag" / "section_chunks.index"
META_PATH = BASE_DIR / "data" / "rag" / "section_chunks_meta.json"
CONFIG_PATH = BASE_DIR / "config" / "university_config.json"


def _load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


_config = _load_config()

PROGRAM_KEYWORDS: dict[str, list[str]] = {
    dept_id: info["keywords"]
    for dept_id, info in _config["departments"].items()
}

SYSTEM_PROMPT = f"""You are the official AI assistant for {_config['university_name']} ({_config['university_abbrev']}), \
a private, technology-focused research university in Chicago.

You help students and prospective applicants get clear, actionable answers about academics, admissions, \
financial aid, campus life, and more.

How to answer:
- Answer based on the provided context. Read it thoroughly and extract every relevant detail.
- Start with a clear heading that captures the topic.
- Use **bold** for key facts, numbers, deadlines, scores, and requirements.
- Use bullet points and numbered lists to organize details.
- Use sub-headers (##) to break longer answers into sections.
- If listing requirements or steps, number them.
- Whenever you mention a specific event or fact, embed its exact raw URL inline immediately after the event name in parentheses, like this: "Event Name (https://...)".
- DO NOT create a "Sources" list at the end of your response. Only use inline links.
- If the context has partial info, present everything you found and briefly note what's missing.
- Never make up facts. If the context truly has nothing relevant, say so briefly and link to {_config['website']}.
- Write like a helpful admissions counselor — warm, direct, and thorough.
"""

def load_index_and_metadata(index_path=INDEX_PATH, meta_path=META_PATH) -> tuple:
    index = faiss.read_index(str(index_path))
    with open(meta_path, "r", encoding="utf-8") as f:
        metadata = json.load(f)
    return index, metadata

def _keyword_match(keyword: str, text: str) -> bool:
    """Match keyword using word boundaries to avoid 'ai' matching 'available'."""
    return bool(re.search(r'\b' + re.escape(keyword) + r'\b', text))


def detect_program(query: str) -> str | None:
    q = query.lower()
    best: tuple[str | None, int] = (None, 0)
    for dept, keywords in PROGRAM_KEYWORDS.items():
        hits = sum(1 for kw in keywords if _keyword_match(kw, q))
        if hits > best[1]:
            best = (dept, hits)
    return best[0]


def get_department_name(dept_id: str) -> str:
    return _config["departments"].get(dept_id, {}).get("name", dept_id.replace("_", " ").title())

_TOPIC_EXPANSIONS = {
    "admissions": "admission requirements application checklist documents deadline GRE TOEFL IELTS",
    "courses": "course prerequisite credit lecture lab description",
    "programs": "program degree curriculum requirements courses credit",
    "housing": "housing residence hall dorm apartment room campus living",
    "financial": "scholarship fellowship financial aid tuition fee cost grant assistantship",
    "career": "career services job internship placement employment recruiting",
    "campus": "campus student life clubs organizations events activities",
    "international": "international student visa I-20 TOEFL IELTS English proficiency",
}


def _detect_topic(query: str) -> str:
    q = query.lower()
    topic_signals = {
        "admissions": ["admission", "apply", "application", "deadline", "gre", "toefl", "ielts", "requirement"],
        "courses": ["course", "prerequisite", "class", "lecture", "credit hour", "cs ", "ece ", "phys "],
        "programs": ["program", "degree", "major", "minor", "curriculum", "ms ", "mba", "phd", "bachelor", "master"],
        "housing": ["housing", "dorm", "residence", "room", "apartment", "living", "campus life"],
        "financial": ["scholarship", "financial", "tuition", "fee", "cost", "aid", "fellowship", "assistantship"],
        "career": ["career", "job", "internship", "placement", "recruit", "employment"],
        "campus": ["campus", "student life", "club", "organization", "event", "activity"],
        "international": ["international", "visa", "i-20", "foreign"],
    }
    best_topic = "general"
    best_hits = 0
    for topic, signals in topic_signals.items():
        hits = sum(1 for s in signals if s in q)
        if hits > best_hits:
            best_topic = topic
            best_hits = hits
    return best_topic


def _build_expanded_query(user_query: str, program: str | None) -> str:
    topic = _detect_topic(user_query)
    expansion = _TOPIC_EXPANSIONS.get(topic, "")
    parts = [user_query]
    if expansion:
        parts.append(expansion)
    if program:
        parts.append(program.replace("_", " "))
    return " ".join(parts)


def retrieve_chunks(
    index,
    metadata: list[dict],
    model: SentenceTransformer,
    user_query: str,
    top_k: int = 6,
    search_k: int = 30,
    department_filter: Optional[str] = None,
    level_filter: Optional[str] = None,
    topic_filter: Optional[str] = None,
    valid_urls: Optional[set[str]] = None,
) -> list[tuple[float, dict]]:
    """Basic FAISS retrieval with optional metadata filters and program boost."""
    program = detect_program(user_query)
    expanded = _build_expanded_query(user_query, program)

    vec = model.encode([expanded], convert_to_numpy=True).astype("float32")
    faiss.normalize_L2(vec)
    scores, indices = index.search(vec, search_k)

    seen: set[str] = set()
    candidates: list[tuple[float, dict]] = []

    for score, idx in zip(scores[0], indices[0]):
        if idx < 0 or idx >= len(metadata):
            continue
        item = metadata[idx]
        text = item.get("text", "").strip()
        if not text or text in seen:
            continue

        if department_filter and item.get("department") != department_filter:
            continue
        if level_filter and item.get("level") != level_filter:
            continue
        if topic_filter and item.get("source_type") != topic_filter:
            continue
        if valid_urls is not None and item.get("source") not in valid_urls:
            continue

        seen.add(text)
        boosted = float(score)
        if program and item.get("department") == program:
            boosted += 0.05
        candidates.append((boosted, item))

    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[:top_k]

def build_context(results: list[tuple[float, dict]]) -> str:
    parts = []
    for rank, (score, item) in enumerate(results, start=1):
        dept = item.get("department", "")
        level = item.get("level", "")
        doc_type = item.get("doc_type", "")
        source = item.get("source", "N/A")
        text = item.get("text", "").strip()
        label = " | ".join(x for x in [dept, level, doc_type] if x and x != "general")
        parts.append(f"[Source {rank} | {label} | url={source}]\n{text}")
    return "\n\n".join(parts)

def generate_answer(user_query: str, context: str, date_str: str = None) -> str:
    from groq import Groq
    import os

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return (
            "**GROQ_API_KEY is not set.**\n\n"
            "Add it to your `.env` file and restart.\n\n"
            f"Retrieved context preview:\n```\n{context[:1500]}\n```"
        )

    client = Groq()
    try:
        sys_prompt = SYSTEM_PROMPT
        if date_str:
            sys_prompt += f"\n\nToday's date is: {date_str}. Use this to resolve relative dates."
            
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": sys_prompt},
                {
                    "role": "user",
                    "content": (
                        f"Here is content from the {_config['university_short']} database:\n\n"
                        f"{context}\n\n"
                        f"Based on all of the above, answer this question thoroughly:\n{user_query}"
                    )
                }
            ],
            max_tokens=1500,
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"Error generating answer: {e}"

def get_sources(results: list[tuple[float, dict]]) -> list[str]:
    seen: set[str] = set()
    sources: list[str] = []
    for _, item in results:
        url = item.get("source", "")
        if url and url not in seen:
            seen.add(url)
            sources.append(url)
    return sources


def get_config() -> dict:
    return _config

def main():
    user_query = input("Enter your question: ").strip()
    if not user_query:
        print("Please enter a valid question.")
        return

    index, metadata = load_index_and_metadata()
    model = SentenceTransformer("all-MiniLM-L6-v2")

    program = detect_program(user_query)
    print(f"\nQuestion : {user_query}")
    print(f"Program  : {get_department_name(program) if program else 'none'}\n")

    t0 = time.time()
    results = retrieve_chunks(index=index, metadata=metadata, model=model, user_query=user_query)
    print(f"Retrieved {len(results)} chunks in {(time.time()-t0)*1000:.0f} ms\n")

    context = build_context(results)
    answer = generate_answer(user_query, context)

    print("Answer:\n")
    print(answer)

    print("\nSources:")
    for src in get_sources(results):
        print(f"  - {src}")


if __name__ == "__main__":
    main()
