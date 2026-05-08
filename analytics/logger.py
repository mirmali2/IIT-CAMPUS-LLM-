"""
Structured logging for queries, answers, feedback, and retrieval metrics.
Logs are stored as JSONL files for easy analysis.
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

BASE_DIR = Path(__file__).resolve().parents[1]
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

QUERY_LOG = LOG_DIR / "queries.jsonl"
FEEDBACK_LOG = LOG_DIR / "feedback.jsonl"
EVENT_LOG = LOG_DIR / "events.jsonl"


def _append_jsonl(path: Path, record: dict) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Query logging
# ---------------------------------------------------------------------------
def log_query(
    query_id: str,
    user_query: str,
    detected_program: Optional[str],
    filters: Optional[dict],
    num_results: int,
    sources: list[str],
    answer_preview: str,
    retrieval_method: str = "hybrid",
    latency_ms: Optional[float] = None,
) -> None:
    _append_jsonl(QUERY_LOG, {
        "event": "query",
        "query_id": query_id,
        "timestamp": _ts(),
        "user_query": user_query,
        "detected_program": detected_program,
        "filters": filters,
        "num_results": num_results,
        "sources": sources,
        "answer_preview": answer_preview[:300],
        "retrieval_method": retrieval_method,
        "latency_ms": latency_ms,
    })


# ---------------------------------------------------------------------------
# Feedback logging
# ---------------------------------------------------------------------------
def log_feedback(
    query_id: str,
    feedback: str,  # "thumbs_up", "thumbs_down", "comment"
    comment: Optional[str] = None,
) -> None:
    _append_jsonl(FEEDBACK_LOG, {
        "event": "feedback",
        "query_id": query_id,
        "timestamp": _ts(),
        "feedback": feedback,
        "comment": comment,
    })


# ---------------------------------------------------------------------------
# General event logging
# ---------------------------------------------------------------------------
def log_event(event_type: str, details: Optional[dict] = None) -> None:
    _append_jsonl(EVENT_LOG, {
        "event": event_type,
        "timestamp": _ts(),
        "details": details or {},
    })


# ---------------------------------------------------------------------------
# Reading logs for analytics
# ---------------------------------------------------------------------------
def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def get_query_logs() -> list[dict]:
    return read_jsonl(QUERY_LOG)


def get_feedback_logs() -> list[dict]:
    return read_jsonl(FEEDBACK_LOG)


def get_event_logs() -> list[dict]:
    return read_jsonl(EVENT_LOG)


# ---------------------------------------------------------------------------
# Summary stats (for dashboard)
# ---------------------------------------------------------------------------
def get_summary_stats() -> dict[str, Any]:
    queries = get_query_logs()
    feedback = get_feedback_logs()

    total_queries = len(queries)
    thumbs_up = sum(1 for f in feedback if f.get("feedback") == "thumbs_up")
    thumbs_down = sum(1 for f in feedback if f.get("feedback") == "thumbs_down")

    # Most queried departments
    dept_counts: dict[str, int] = {}
    for q in queries:
        dept = q.get("detected_program") or "general"
        dept_counts[dept] = dept_counts.get(dept, 0) + 1

    # Average latency
    latencies = [q["latency_ms"] for q in queries if q.get("latency_ms")]
    avg_latency = sum(latencies) / len(latencies) if latencies else 0

    # Queries per day
    daily_counts: dict[str, int] = {}
    for q in queries:
        day = q.get("timestamp", "")[:10]
        if day:
            daily_counts[day] = daily_counts.get(day, 0) + 1

    return {
        "total_queries": total_queries,
        "thumbs_up": thumbs_up,
        "thumbs_down": thumbs_down,
        "satisfaction_rate": thumbs_up / max(thumbs_up + thumbs_down, 1),
        "dept_counts": dept_counts,
        "avg_latency_ms": round(avg_latency, 1),
        "daily_counts": daily_counts,
    }


def generate_query_id() -> str:
    return uuid.uuid4().hex[:12]
