from __future__ import annotations

import logging
import math
import re
import statistics
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from backend.core.errors import http_error
from backend.repositories.semantic_evaluation_repository import (
    load_semantic_eval_set,
    save_semantic_evaluation_run,
)
from backend.repositories.workspace_state import utc_iso_timestamp
from backend.services.embedding_service import get_embedding_service
from backend.services.semantic_index_service import semantic_index_service
from backend.services.semantic_search_service import semantic_search_service


logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def _tokenize(text: str) -> List[str]:
    return [token.casefold() for token in _TOKEN_RE.findall(str(text or ""))]


class _SimpleBm25:
    def __init__(self, documents: Sequence[str]) -> None:
        self._documents = list(documents)
        self._tokenized = [_tokenize(document) for document in self._documents]
        self._doc_freqs: List[Dict[str, int]] = []
        self._idf: Dict[str, float] = {}
        self._doc_lengths = [len(tokens) for tokens in self._tokenized]
        self._avgdl = sum(self._doc_lengths) / max(1, len(self._doc_lengths))
        self._build()

    def _build(self) -> None:
        document_frequency: Dict[str, int] = {}
        for tokens in self._tokenized:
            frequencies: Dict[str, int] = {}
            for token in tokens:
                frequencies[token] = frequencies.get(token, 0) + 1
            self._doc_freqs.append(frequencies)
            for token in frequencies:
                document_frequency[token] = document_frequency.get(token, 0) + 1

        document_count = max(1, len(self._tokenized))
        for token, frequency in document_frequency.items():
            self._idf[token] = math.log(1 + (document_count - frequency + 0.5) / (frequency + 0.5))

    def get_scores(self, query: str) -> List[float]:
        query_tokens = _tokenize(query)
        if not query_tokens:
            return [0.0 for _ in self._tokenized]
        k1 = 1.5
        b = 0.75
        scores: List[float] = []
        for doc_index, frequencies in enumerate(self._doc_freqs):
            score = 0.0
            dl = self._doc_lengths[doc_index] or 1
            for token in query_tokens:
                freq = frequencies.get(token, 0)
                if not freq:
                    continue
                idf = self._idf.get(token, 0.0)
                numerator = freq * (k1 + 1)
                denominator = freq + k1 * (1 - b + b * dl / max(1e-6, self._avgdl))
                score += idf * numerator / denominator
            scores.append(score)
        return scores


class SemanticEvaluationService:
    def __init__(self) -> None:
        self._embedding_service = get_embedding_service()
        self._index_service = semantic_index_service
        self._search_service = semantic_search_service

    def run_evaluation(
        self,
        *,
        eval_set_id: Optional[str] = None,
        top_k: int = 10,
        include_baseline: bool = True,
    ) -> Dict[str, Any]:
        target_eval_set = str(eval_set_id or "default").strip() or "default"
        eval_set = self.load_eval_set(target_eval_set)
        queries = eval_set.get("queries") if isinstance(eval_set.get("queries"), list) else []
        if not queries:
            raise http_error(404, "SEMANTIC_EVAL_SET_EMPTY", "El eval set no existe o no contiene queries.")

        state = self._index_service.load_active_state()
        if not state.get("ready"):
            raise http_error(409, "SEMANTIC_INDEX_NOT_READY", "El índice semántico no está listo para evaluación.")

        chunks = state.get("chunks") or []
        chunk_texts = [str(chunk.get("chunk_text") or "") for chunk in chunks]
        bm25 = _SimpleBm25(chunk_texts) if include_baseline else None

        judged_query_count = 0
        semantic_recall5: List[float] = []
        semantic_ndcg10: List[float] = []
        ann_recalls: List[float] = []
        duplicate_rates: List[float] = []
        latencies_ms: List[int] = []
        traceability_hits = 0
        traceability_total = 0
        bm25_recall5: List[float] = []
        bm25_ndcg10: List[float] = []
        query_reports: List[Dict[str, Any]] = []

        for query_entry in queries:
            query_text = str(query_entry.get("query") or "").strip()
            if not query_text:
                continue
            expected = [
                str(chunk_id).strip()
                for chunk_id in (query_entry.get("expected_relevant_chunks") or [])
                if str(chunk_id).strip()
            ]
            if expected:
                judged_query_count += 1

            search_response = self._search_service.search_semantic_chunks(
                query_text,
                top_k=top_k,
            )
            latencies_ms.append(int(search_response.get("query_time_ms") or 0))
            semantic_results = search_response.get("results") if isinstance(search_response.get("results"), list) else []
            semantic_ids = [str(result.get("result_id") or "").strip() for result in semantic_results]
            duplicate_rates.append(self._duplicate_rate(semantic_results, top_k=top_k))

            for result in semantic_results[: min(len(semantic_results), top_k)]:
                traceability_total += 1
                metadata = result.get("metadata") if isinstance(result.get("metadata"), dict) else {}
                location = result.get("location") if isinstance(result.get("location"), dict) else {}
                if metadata.get("source_hash") and metadata.get("chunk_id") and location.get("position"):
                    traceability_hits += 1

            if expected:
                semantic_recall5.append(self._recall_at_k(semantic_ids, expected, k=min(5, top_k)))
                semantic_ndcg10.append(self._ndcg_at_k(semantic_ids, expected, k=min(10, top_k)))

            query_embedding = np.asarray(
                self._embedding_service.encode_text(query_text, normalize=True),
                dtype=np.float32,
            ).reshape(-1)
            exact_results = self._index_service.exact_search(query_embedding, top_k=top_k)
            exact_ids = [str(item.get("chunk_id") or "").strip() for item in exact_results]
            ann_recalls.append(self._overlap_at_k(semantic_ids, exact_ids, k=top_k))

            baseline_results: List[Dict[str, Any]] = []
            if bm25 is not None:
                scores = bm25.get_scores(query_text)
                ranked_indices = np.argsort(np.asarray(scores))[::-1][: max(1, top_k)]
                baseline_ids = [str(chunks[int(index)].get("chunk_id") or "").strip() for index in ranked_indices]
                if expected:
                    bm25_recall5.append(self._recall_at_k(baseline_ids, expected, k=min(5, top_k)))
                    bm25_ndcg10.append(self._ndcg_at_k(baseline_ids, expected, k=min(10, top_k)))
                baseline_results = [
                    {
                        "chunk_id": chunks[int(index)].get("chunk_id"),
                        "score": float(scores[int(index)]),
                    }
                    for index in ranked_indices
                ]

            query_reports.append(
                {
                    "query_id": query_entry.get("query_id"),
                    "query": query_text,
                    "category": query_entry.get("category"),
                    "expected_relevant_chunks": expected,
                    "semantic_result_ids": semantic_ids,
                    "baseline_results": baseline_results if include_baseline else [],
                }
            )

        metrics = {
            "query_count": len(query_reports),
            "judged_query_count": judged_query_count,
            "recall_at_5": self._mean(semantic_recall5),
            "ndcg_at_10": self._mean(semantic_ndcg10),
            "p95_latency_ms": self._p95(latencies_ms),
            "traceability_rate": (traceability_hits / traceability_total) if traceability_total else 0.0,
            "duplicate_rate_top10": self._mean(duplicate_rates),
            "ann_recall": self._mean(ann_recalls),
        }
        comparisons = {}
        if include_baseline:
            comparisons["bm25"] = {
                "recall_at_5": self._mean(bm25_recall5),
                "ndcg_at_10": self._mean(bm25_ndcg10),
            }

        status = "complete" if judged_query_count == len(query_reports) and judged_query_count > 0 else "incomplete"
        run_id = f"eval-{state.get('active_index_version') or 'empty'}-{int(time.time())}"
        report = {
            "run_id": run_id,
            "status": status,
            "eval_set_id": target_eval_set,
            "index_version": state.get("active_index_version") or "",
            "corpus_version": state.get("corpus_version") or "",
            "query_count": len(query_reports),
            "metrics": metrics,
            "comparisons": comparisons,
            "queries": query_reports,
            "created_at": utc_iso_timestamp(datetime.now(timezone.utc)),
        }
        save_semantic_evaluation_run(report)
        logger.info(
            "[semantic_eval] eval_set=%s queries=%d judged=%d status=%s index_version=%s",
            target_eval_set,
            len(query_reports),
            judged_query_count,
            status,
            state.get("active_index_version") or "",
        )
        return {
            "run_id": run_id,
            "status": status,
            "metrics": metrics,
            "comparisons": comparisons,
        }

    def load_eval_set(self, eval_set_id: str) -> Dict[str, Any]:
        eval_set = load_semantic_eval_set(eval_set_id)
        if not eval_set and eval_set_id == "smoke":
            return self._build_smoke_eval_set()
        if not eval_set:
            raise http_error(404, "SEMANTIC_EVAL_SET_NOT_FOUND", f"No existe el eval set '{eval_set_id}'.")
        return eval_set

    def _build_smoke_eval_set(self) -> Dict[str, Any]:
        state = self._index_service.load_active_state()
        chunks = state.get("chunks") or []
        queries: List[Dict[str, Any]] = []
        for index, chunk in enumerate(chunks):
            chunk_id = str(chunk.get("chunk_id") or "").strip()
            chunk_text = str(chunk.get("chunk_text") or "").strip()
            if not chunk_id or not chunk_text:
                continue
            query = self._build_smoke_query(chunk_text)
            if not query:
                continue
            queries.append(
                {
                    "query_id": f"smoke-{index + 1}",
                    "query": query,
                    "category": "autogenerated-smoke",
                    "expected_relevant_chunks": [chunk_id],
                }
            )
            if len(queries) >= 5:
                break
        if not queries:
            raise http_error(404, "SEMANTIC_EVAL_SET_EMPTY", "No hay chunks suficientes para construir un smoke eval set.")
        return {
            "eval_set_id": "smoke",
            "kind": "autogenerated-smoke",
            "query_count": len(queries),
            "queries": queries,
        }

    def _build_smoke_query(self, chunk_text: str) -> str:
        tokens = _tokenize(chunk_text)
        if not tokens:
            return ""
        return " ".join(tokens[: min(14, len(tokens))])

    def _recall_at_k(self, ranked_ids: Sequence[str], expected_ids: Sequence[str], *, k: int) -> float:
        if not expected_ids:
            return 0.0
        ranked = {value for value in ranked_ids[:k] if value}
        return 1.0 if ranked.intersection(expected_ids) else 0.0

    def _ndcg_at_k(self, ranked_ids: Sequence[str], expected_ids: Sequence[str], *, k: int) -> float:
        if not expected_ids:
            return 0.0
        dcg = 0.0
        for index, chunk_id in enumerate(ranked_ids[:k], start=1):
            relevance = 1.0 if chunk_id in expected_ids else 0.0
            if relevance:
                dcg += relevance / math.log2(index + 1)
        ideal_hits = min(len(expected_ids), k)
        ideal_dcg = sum(1.0 / math.log2(index + 1) for index in range(1, ideal_hits + 1))
        return dcg / ideal_dcg if ideal_dcg else 0.0

    def _overlap_at_k(self, ann_ids: Sequence[str], exact_ids: Sequence[str], *, k: int) -> float:
        ann_top = {value for value in ann_ids[:k] if value}
        exact_top = {value for value in exact_ids[:k] if value}
        if not exact_top:
            return 0.0
        return len(ann_top & exact_top) / len(exact_top)

    def _duplicate_rate(self, results: Sequence[Dict[str, Any]], *, top_k: int) -> float:
        seen: set[str] = set()
        duplicates = 0
        total = 0
        for result in list(results)[:top_k]:
            total += 1
            chunk_text = str(result.get("chunk_text") or "").strip().casefold()
            if not chunk_text:
                continue
            if chunk_text in seen:
                duplicates += 1
            else:
                seen.add(chunk_text)
        return duplicates / total if total else 0.0

    def _mean(self, values: Sequence[float]) -> float:
        return float(statistics.fmean(values)) if values else 0.0

    def _p95(self, values: Sequence[int]) -> float:
        if not values:
            return 0.0
        ordered = sorted(values)
        index = max(0, math.ceil(0.95 * len(ordered)) - 1)
        return float(ordered[index])


semantic_evaluation_service = SemanticEvaluationService()
