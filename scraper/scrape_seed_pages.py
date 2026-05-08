from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import List

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parents[1]
SEEDS_PATH = BASE_DIR / "config" / "seeds.json"
RAW_OUT = BASE_DIR / "data" / "raw" / "seed_pages.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IITAcademicRAG/1.0; +student-project)"
}


@dataclass
class PageRecord:
    source_type: str
    category: str
    url: str
    title: str
    content: str
    collected_at: str


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fetch_page(url: str) -> str:
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.text


def extract_text(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "lxml")

    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    title = soup.title.get_text(" ", strip=True) if soup.title else "Untitled"

    # Try common content containers first
    candidates = []
    for selector in ["main", "article", ".main-content", "#main-content", ".page-content"]:
        candidates.extend(soup.select(selector))

    if candidates:
        text = " ".join(node.get_text(" ", strip=True) for node in candidates)
    else:
        text = soup.get_text(" ", strip=True)

    return title, clean_text(text)


def load_seeds() -> List[dict]:
    with open(SEEDS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    seeds = load_seeds()
    records: List[PageRecord] = []

    for seed in seeds:
        try:
            html = fetch_page(seed["url"])
            title, content = extract_text(html)

            records.append(
                PageRecord(
                    source_type=seed["source_type"],
                    category=seed["category"],
                    url=seed["url"],
                    title=title,
                    content=content,
                    collected_at=datetime.now(timezone.utc).isoformat(),
                )
            )
            print(f"OK  - {seed['url']}")
        except Exception as exc:
            print(f"ERR - {seed['url']} - {exc}")

    RAW_OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(RAW_OUT, "w", encoding="utf-8") as f:
        json.dump([asdict(r) for r in records], f, indent=2, ensure_ascii=False)

    print(f"\nSaved {len(records)} records to {RAW_OUT}")


if __name__ == "__main__":
    main()