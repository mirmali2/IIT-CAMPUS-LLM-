"""
Hybrid retrieval (BM25 + FAISS) with cross-encoder reranking.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Optional

import faiss
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

BASE_DIR = Path(__file__).resolve().parents[1]
INDEX_PATH = BASE_DIR / "data" / "rag" / "section_chunks.index"
META_PATH = BASE_DIR / "data" / "rag" / "section_chunks_meta.json"

_SPLIT_RE = re.compile(r"\W+")


def tokenize(text: str) -> list[str]:
    return [t for t in _SPLIT_RE.split(text.lower()) if len(t) > 1]

class HybridRetriever:
    """
    Two-stage retriever:
      1. Candidates from BM25 (keyword) + FAISS (semantic), fused via RRF
      2. Re-scored by a cross-encoder for final ranking
    """

    def __init__(
        self,
        embed_model_name: str = "all-MiniLM-L6-v2",
        rerank_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
    ):
        self.faiss_index = faiss.read_index(str(INDEX_PATH))
        with open(META_PATH, "r", encoding="utf-8") as f:
            self.metadata: list[dict] = json.load(f)

        self.embed_model = SentenceTransformer(embed_model_name)

        corpus_tokens = [tokenize(m.get("text", "")) for m in self.metadata]
        self.bm25 = BM25Okapi(corpus_tokens)

        self.reranker = CrossEncoder(rerank_model_name)

    def _faiss_search(self, query: str, k: int) -> list[tuple[int, float]]:
        vec = self.embed_model.encode([query], convert_to_numpy=True).astype("float32")
        faiss.normalize_L2(vec)
        scores, indices = self.faiss_index.search(vec, k)
        return [
            (int(idx), float(score))
            for idx, score in zip(indices[0], scores[0])
            if idx >= 0
        ]

    def _bm25_search(self, query: str, k: int) -> list[tuple[int, float]]:
        tokens = tokenize(query)
        scores = self.bm25.get_scores(tokens)
        top_idx = np.argsort(scores)[::-1][:k]
        return [(int(i), float(scores[i])) for i in top_idx if scores[i] > 0]

    @staticmethod
    def reciprocal_rank_fusion(
        *result_lists: list[tuple[int, float]],
        k: int = 60,
    ) -> list[tuple[int, float]]:
        """Merge multiple ranked lists using RRF.  Returns (idx, rrf_score) sorted."""
        rrf: dict[int, float] = {}
        for results in result_lists:
            for rank, (idx, _score) in enumerate(results):
                rrf[idx] = rrf.get(idx, 0.0) + 1.0 / (k + rank + 1)
        return sorted(rrf.items(), key=lambda x: x[1], reverse=True)

    def rerank(
        self,
        query: str,
        candidates: list[tuple[int, float]],
        top_k: int,
    ) -> list[tuple[float, dict]]:
        if not candidates:
            return []

        pairs = [(query, self.metadata[idx].get("text", "")) for idx, _ in candidates]
        ce_scores = self.reranker.predict(pairs)

        scored = [
            (float(ce_scores[i]), self.metadata[candidates[i][0]])
            for i in range(len(candidates))
        ]
        scored.sort(key=lambda x: x[0], reverse=True)

        seen: set[str] = set()
        unique: list[tuple[float, dict]] = []
        for score, item in scored:
            text = item.get("text", "").strip()
            if text and text not in seen:
                seen.add(text)
                unique.append((score, item))
                if len(unique) == top_k:
                    break
        return unique

    def search(
        self,
        query: str,
        top_k: int = 6,
        candidate_k: int = 40,
        department_filter: Optional[str] = None,
        level_filter: Optional[str] = None,
        topic_filter: Optional[str] = None,
    ) -> list[tuple[float, dict]]:
        """
        Full hybrid pipeline:
          1. Gather candidates from FAISS + BM25
          2. Fuse with RRF
          3. Apply metadata filters
          4. Rerank with cross-encoder
          5. Return top_k results
        """
        faiss_results = self._faiss_search(query, candidate_k)
        bm25_results = self._bm25_search(query, candidate_k)
        fused = self.reciprocal_rank_fusion(faiss_results, bm25_results)

        if department_filter or level_filter or topic_filter:
            filtered: list[tuple[int, float]] = []
            for idx, score in fused:
                if idx >= len(self.metadata):
                    continue
                item = self.metadata[idx]
                if department_filter and item.get("department") != department_filter:
                    continue
                if level_filter and item.get("level") != level_filter:
                    continue
                if topic_filter and item.get("source_type") != topic_filter:
                    continue
                filtered.append((idx, score))
            fused = filtered

        rerank_pool = fused[: top_k * 4]
        return self.rerank(query, rerank_pool, top_k)
