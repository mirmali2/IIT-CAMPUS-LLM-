"""
Automated crawling, freshness checking, and reindexing pipeline.

Usage:
  python scraper/auto_crawl.py               # Check freshness + recrawl stale pages
  python scraper/auto_crawl.py --force        # Force recrawl everything
  python scraper/auto_crawl.py --full-rebuild # Recrawl + clean + chunk + reindex
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from scraper.scrape_seed_pages import fetch_page, extract_text, load_seeds, HEADERS

RAW_PATH = BASE_DIR / "data" / "raw" / "seed_pages.json"
FRESHNESS_PATH = BASE_DIR / "data" / "raw" / "freshness.json"

STALE_DAYS = 7


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def load_freshness() -> dict[str, dict]:
    if FRESHNESS_PATH.exists():
        with open(FRESHNESS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_freshness(data: dict[str, dict]) -> None:
    FRESHNESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(FRESHNESS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def is_stale(freshness_entry: dict, stale_days: int = STALE_DAYS) -> bool:
    last_crawl = freshness_entry.get("last_crawl")
    if not last_crawl:
        return True
    try:
        dt = datetime.fromisoformat(last_crawl)
        return datetime.now(timezone.utc) - dt > timedelta(days=stale_days)
    except (ValueError, TypeError):
        return True


def check_for_changes(url: str, old_hash: str | None) -> tuple[bool, str, str, str]:
    """Fetch a page, return (changed, new_hash, title, content)."""
    html = fetch_page(url)
    title, content = extract_text(html)
    new_hash = content_hash(content)
    changed = old_hash is None or new_hash != old_hash
    return changed, new_hash, title, content


def crawl(force: bool = False) -> list[dict]:
    seeds = load_seeds()
    freshness = load_freshness()
    records: list[dict] = []

    existing: dict[str, dict] = {}
    if RAW_PATH.exists():
        with open(RAW_PATH, "r", encoding="utf-8") as f:
            for rec in json.load(f):
                existing[rec["url"]] = rec

    updated = 0
    skipped = 0
    failed = 0

    for seed in seeds:
        url = seed["url"]
        entry = freshness.get(url, {})

        if not force and not is_stale(entry):
            if url in existing:
                records.append(existing[url])
            skipped += 1
            continue

        try:
            old_hash = entry.get("content_hash")
            changed, new_hash, title, content = check_for_changes(url, old_hash)

            now = datetime.now(timezone.utc).isoformat()

            if changed or force:
                records.append({
                    "source_type": seed["source_type"],
                    "category": seed["category"],
                    "department": seed.get("department", "general"),
                    "level": seed.get("level", "general"),
                    "url": url,
                    "title": title,
                    "content": content,
                    "collected_at": now,
                })
                freshness[url] = {
                    "last_crawl": now,
                    "content_hash": new_hash,
                    "changed": True,
                }
                updated += 1
                status = "UPDATED" if old_hash else "NEW    "
                print(f"  {status} {url}")
            else:
                if url in existing:
                    records.append(existing[url])
                freshness[url] = {
                    "last_crawl": now,
                    "content_hash": new_hash,
                    "changed": False,
                }
                skipped += 1
                print(f"  SAME    {url}")

        except Exception as exc:
            print(f"  FAIL    {url} - {exc}")
            if url in existing:
                records.append(existing[url])
            failed += 1

    RAW_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(RAW_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)

    save_freshness(freshness)

    print(f"\nCrawl complete: {updated} updated, {skipped} unchanged, {failed} failed")
    print(f"Total records: {len(records)}")

    return records


def full_rebuild():
    """Run the full pipeline: crawl -> clean -> chunk -> build index."""
    print("=" * 60)
    print("STEP 1/4: Crawling seed pages")
    print("=" * 60)
    crawl(force=True)

    steps = [
        ("STEP 2/4: Cleaning & structuring", [sys.executable, str(BASE_DIR / "processed" / "clean_and_structure.py")]),
        ("STEP 3/4: Chunking", [sys.executable, str(BASE_DIR / "chunking" / "chunk_compare.py")]),
        ("STEP 4/4: Building FAISS index", [sys.executable, str(BASE_DIR / "rag" / "build_faiss.py")]),
    ]

    for label, cmd in steps:
        print(f"\n{'=' * 60}")
        print(label)
        print("=" * 60)
        result = subprocess.run(cmd, cwd=str(BASE_DIR))
        if result.returncode != 0:
            print(f"ERROR: {label} failed with exit code {result.returncode}")
            sys.exit(1)

    print(f"\n{'=' * 60}")
    print("FULL REBUILD COMPLETE")
    print("=" * 60)


def main():
    if "--full-rebuild" in sys.argv:
        full_rebuild()
    else:
        force = "--force" in sys.argv
        if force:
            print("Force-crawling all seed pages...\n")
        else:
            print(f"Checking freshness (stale after {STALE_DAYS} days)...\n")
        crawl(force=force)


if __name__ == "__main__":
    main()
