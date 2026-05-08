from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List

BASE_DIR = Path(__file__).resolve().parents[1]
RAW_PATH = BASE_DIR / "data" / "raw" / "seed_pages.json"
PROCESSED_PATH = BASE_DIR / "data" / "processed" / "seed_pages_clean.json"


NOISE_PATTERNS = [
    r"Skip to main content",
    r"Illinois Institute of Technology",
    r"Apply Visit Campus Directory",
    r"Current Students",
    r"Faculty and Staff",
    r"Alumni",
    r"Resources For",
    r"Consumer Information",
    r"Academic Calendar",
    r"Emergency Information",
    r"Office of Technology Services",
    r"Student Health and Wellness Center",
    r"Contact Us",
    r"Social Media",
    r"Facebook",
    r"Twitter",
    r"Instagram",
    r"LinkedIn",
    r"YouTube",
    r"Back to Top",
    r"Print Options",
    r"Send Page to Printer",
    r"Download Page \(PDF\)",
    r"AZ Index",
    r"Give to Illinois Tech",
    r"Media Illinois Tech Portal",
    r"We use technologies such as cookies",
    r"privacy and cookie statement",
    r"Dismiss Privacy Statement",
]

# Map URL path segments → department labels
DEPARTMENT_URL_MAP = {
    "computer-science": "cs",
    "/cs/": "cs",
    "/csp/": "cs",
    "electrical-computer-engineering": "ece",
    "/ece/": "ece",
    "mechanical-materials-aerospace": "mechanical_engineering",
    "/mmae/": "mechanical_engineering",
    "chemical-engineering": "chemical_engineering",
    "/che/": "chemical_engineering",
    "civil-engineering": "civil_engineering",
    "/ce/": "civil_engineering",
    "industrial-engineering": "industrial_engineering",
    "/ie/": "industrial_engineering",
    "architecture": "architecture",
    "/arch/": "architecture",
    "business": "business",
    "/mgt/": "business",
    "mathematics": "math",
    "/math/": "math",
    "physics": "physics",
    "/phys/": "physics",
    "chemistry": "chemistry",
    "/chem/": "chemistry",
    "biology": "biology",
    "/biol/": "biology",
    "psychology": "psychology",
    "/psyc/": "psychology",
    "information-technology": "itm",
    "science": "science",
    "engineering": "engineering",
}


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def remove_noise(text: str) -> str:
    cleaned = text
    for pattern in NOISE_PATTERNS:
        cleaned = re.sub(pattern, " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\|+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_department_from_url(url: str) -> str:
    for segment, dept in DEPARTMENT_URL_MAP.items():
        if segment in url:
            return dept
    return "general"


def extract_level_from_url(url: str) -> str:
    if "/graduate/" in url or "graduate-admission" in url:
        return "graduate"
    if "/undergraduate/" in url or "undergraduate-admission" in url:
        return "undergraduate"
    if "/courses/" in url:
        return "courses"
    return "general"


def classify_doc_type(source_type: str, category: str, title: str, content: str) -> str:
    text = f"{category} {title} {content}".lower()

    if source_type == "course_catalog":
        # Course listings have department prefix + 3-digit number
        if re.search(r"\b[a-z]{2,5}\s+\d{3}\b", text):
            return "course_listing"
        if any(k in text for k in ["master", "ms ", "mcs", "mba", "phd", "program", "degree", "curriculum", "requirement"]):
            return "program_requirements"
        if any(k in text for k in ["college of", "department of", "school of"]):
            return "college_overview"
        return "catalog_page"

    if source_type == "admissions_policy":
        if "deadline" in text:
            return "admissions_deadlines"
        if any(k in text for k in ["requirement", "checklist", "document"]):
            return "admissions_requirements"
        if any(k in text for k in ["tuition", "fee", "cost"]):
            return "tuition_fees"
        if any(k in text for k in ["scholarship", "financial aid", "grant", "fellowship"]):
            return "financial_aid"
        if "international" in text:
            return "international_admissions"
        if any(k in text for k in ["apply", "application", "how to"]):
            return "application_process"
        return "admissions_page"

    if source_type == "campus_info":
        if any(k in text for k in ["housing", "residence", "dorm"]):
            return "housing"
        if "career" in text:
            return "career_services"
        return "campus_info"

    return "general"


def trim_content(text: str, max_words: int = 2500) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words])


def process_record(record: Dict) -> Dict:
    content = normalize_whitespace(record.get("content", ""))
    content = remove_noise(content)
    content = trim_content(content)

    url = record.get("url", "")
    source_type = record.get("source_type", "")
    category = record.get("category", "")
    title = record.get("title", "")

    doc_type = classify_doc_type(source_type, category, title, content)

    # Prefer seed-provided metadata, fall back to URL inference
    department = record.get("department") or extract_department_from_url(url)
    level = record.get("level") or extract_level_from_url(url)

    return {
        "source_type": source_type,
        "category": category,
        "doc_type": doc_type,
        "department": department,
        "level": level,
        "url": url,
        "title": title,
        "content": content,
        "word_count": len(content.split()),
        "collected_at": record.get("collected_at", ""),
    }


def main() -> None:
    with open(RAW_PATH, "r", encoding="utf-8") as f:
        raw_records: List[Dict] = json.load(f)

    processed = [process_record(r) for r in raw_records]

    PROCESSED_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(PROCESSED_PATH, "w", encoding="utf-8") as f:
        json.dump(processed, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(processed)} cleaned records to {PROCESSED_PATH}")

    print("\nSample output:")
    for rec in processed[:3]:
        print("-" * 80)
        print(f"title      : {rec['title']}")
        print(f"doc_type   : {rec['doc_type']}")
        print(f"department : {rec['department']}")
        print(f"level      : {rec['level']}")
        print(f"word_count : {rec['word_count']}")
        print(f"content    : {rec['content'][:300]}...")


if __name__ == "__main__":
    main()
