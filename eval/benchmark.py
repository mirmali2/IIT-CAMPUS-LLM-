"""
Evaluation benchmark for the IIT Academic RAG system.

Measures:
  1. Retrieval Accuracy  — do retrieved chunks contain expected keywords?
  2. Department Accuracy  — does the system detect the correct department?
  3. Doc-Type Relevance   — are the right doc types surfaced?
  4. Answer Faithfulness  — does the generated answer stay grounded in context?

Run:  python eval/benchmark.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from rag.ask import (
    build_context,
    detect_program,
    generate_answer,
    get_sources,
    load_index_and_metadata,
    retrieve_chunks,
)
from sentence_transformers import SentenceTransformer

TEST_PATH = BASE_DIR / "eval" / "test_questions.json"
REPORT_PATH = BASE_DIR / "eval" / "benchmark_report.json"


def load_tests() -> list[dict]:
    with open(TEST_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def keyword_hit_rate(retrieved_text: str, expected_keywords: list[str]) -> float:
    """Fraction of expected keywords found in the combined retrieved text."""
    text_lower = retrieved_text.lower()
    if not expected_keywords:
        return 1.0
    hits = sum(1 for kw in expected_keywords if kw.lower() in text_lower)
    return hits / len(expected_keywords)


def doc_type_overlap(results: list[tuple[float, dict]], expected_types: list[str]) -> float:
    """Fraction of expected doc types that appear in the results."""
    if not expected_types:
        return 1.0
    retrieved_types = {item.get("doc_type", "") for _, item in results}
    hits = sum(1 for dt in expected_types if dt in retrieved_types)
    return hits / len(expected_types)


def answer_faithfulness(answer: str, context: str) -> float:
    """
    Simple faithfulness check: what fraction of *sentences* in the answer
    have at least one non-trivial word overlap with the context?
    (A rough heuristic — proper NLI-based checks would be better.)
    """
    if not answer or not context:
        return 0.0

    context_words = set(context.lower().split())
    stopwords = {"the", "a", "an", "is", "are", "was", "were", "be", "to", "of",
                 "and", "in", "for", "on", "at", "by", "it", "or", "not", "with",
                 "this", "that", "from", "as", "but", "if", "so", "no", "do"}
    context_words -= stopwords

    sentences = [s.strip() for s in answer.replace("\n", ". ").split(". ") if len(s.strip()) > 10]
    if not sentences:
        return 1.0

    grounded = 0
    for sentence in sentences:
        words = set(sentence.lower().split()) - stopwords
        if words & context_words:
            grounded += 1

    return grounded / len(sentences)


def run_benchmark(use_llm: bool = False):
    tests = load_tests()
    print(f"Loaded {len(tests)} test questions\n")

    index, metadata = load_index_and_metadata()
    model = SentenceTransformer("all-MiniLM-L6-v2")

    results_report: list[dict] = []
    totals = {
        "keyword_hit_rate": 0.0,
        "dept_accuracy": 0.0,
        "doc_type_overlap": 0.0,
        "faithfulness": 0.0,
    }

    for i, test in enumerate(tests):
        qid = test["id"]
        question = test["question"]
        print(f"[{i+1}/{len(tests)}] {qid}: {question}")

        t0 = time.time()
        results = retrieve_chunks(
            index=index, metadata=metadata, model=model, user_query=question,
        )
        retrieval_ms = (time.time() - t0) * 1000

        combined_text = " ".join(item.get("text", "") for _, item in results)
        context = build_context(results)

        # Metrics
        khr = keyword_hit_rate(combined_text, test.get("expected_keywords", []))
        dto = doc_type_overlap(results, test.get("expected_doc_types", []))

        detected = detect_program(question)
        expected_dept = test.get("expected_department")
        dept_match = 1.0 if detected == expected_dept else 0.0

        faith = 0.0
        answer = ""
        if use_llm:
            answer = generate_answer(question, context)
            faith = answer_faithfulness(answer, context)

        totals["keyword_hit_rate"] += khr
        totals["dept_accuracy"] += dept_match
        totals["doc_type_overlap"] += dto
        totals["faithfulness"] += faith

        entry = {
            "id": qid,
            "question": question,
            "keyword_hit_rate": round(khr, 3),
            "dept_detected": detected,
            "dept_expected": expected_dept,
            "dept_match": dept_match,
            "doc_type_overlap": round(dto, 3),
            "faithfulness": round(faith, 3) if use_llm else "skipped",
            "retrieval_ms": round(retrieval_ms, 1),
            "num_results": len(results),
            "sources": get_sources(results),
        }
        if use_llm:
            entry["answer_preview"] = answer[:300]

        results_report.append(entry)

        status = "PASS" if khr >= 0.5 and dto >= 0.5 else "LOW "
        print(f"  {status}  khr={khr:.2f}  dto={dto:.2f}  dept={'OK' if dept_match else 'MISS'}  {retrieval_ms:.0f}ms")

    n = len(tests)
    summary = {
        "total_questions": n,
        "avg_keyword_hit_rate": round(totals["keyword_hit_rate"] / n, 3),
        "avg_dept_accuracy": round(totals["dept_accuracy"] / n, 3),
        "avg_doc_type_overlap": round(totals["doc_type_overlap"] / n, 3),
        "avg_faithfulness": round(totals["faithfulness"] / n, 3) if use_llm else "skipped",
        "llm_evaluation": use_llm,
    }

    report = {"summary": summary, "results": results_report}

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"\n{'='*60}")
    print(f"BENCHMARK SUMMARY ({n} questions)")
    print(f"{'='*60}")
    print(f"  Keyword Hit Rate : {summary['avg_keyword_hit_rate']:.1%}")
    print(f"  Dept Accuracy    : {summary['avg_dept_accuracy']:.1%}")
    print(f"  Doc-Type Overlap : {summary['avg_doc_type_overlap']:.1%}")
    if use_llm:
        print(f"  Faithfulness     : {summary['avg_faithfulness']:.1%}")
    print(f"\nFull report saved to: {REPORT_PATH}")


if __name__ == "__main__":
    use_llm = "--llm" in sys.argv
    if use_llm:
        print("Running with LLM evaluation (requires ANTHROPIC_API_KEY)\n")
    else:
        print("Running retrieval-only evaluation (add --llm for full eval)\n")
    run_benchmark(use_llm=use_llm)
