from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Sequence, Set

import numpy as np

from backend.core.errors import http_error
from backend.services.embedding_service import get_embedding_service
from backend.services.search_scope_service import search_scope_service
from backend.services.semantic_source_summary_service import semantic_source_summary_service
from backend.services.semantic_source_expansion_service import semantic_source_expansion_service


def _normalize_id(value: Any) -> str:
    return str(value or "").strip()


class SemanticSearchV2Service:
    def __init__(self) -> None:
        self._embedding_service = get_embedding_service()

    def validate_query(self, query: str) -> str:
        normalized = str(query or "").strip()
        if len(normalized) < 3:
            raise http_error(400, "SEMANTIC_QUERY_TOO_SHORT", "La query debe tener suficiente contenido semántico.")
        return normalized

    def search(
        self,
        query: str,
        *,
        scope_keys: Optional[Sequence[str]] = None,
        source_ids: Optional[Sequence[str]] = None,
        source_top_k: int = 5,
        top_k: int = 10,
        excerpt_count: int = 2,
        excerpt_max_chars: int = 500,
    ) -> Dict[str, Any]:
        normalized_query = self.validate_query(query)
        start_time = time.perf_counter()

        # Embed the query once
        query_embedding = np.asarray(
            self._embedding_service.encode_text(normalized_query, normalize=True),
            dtype=np.float32,
        ).reshape(-1)

        # Resolve scope filter to allowed source hashes
        allowed_hashes: Optional[Set[str]] = None
        if scope_keys:
            filters = search_scope_service.resolve_scope_filters(list(scope_keys))
            pdf_hashes = filters.get("pdf_hashes") or set()
            if pdf_hashes:
                allowed_hashes = pdf_hashes

        # Step 1: search summaries (dense) to find the most relevant papers
        summary_hits = semantic_source_summary_service.search_summaries_dense(
            query_embedding,
            allowed_hashes=allowed_hashes,
            top_k=source_top_k,
        )

        if not summary_hits:
            return {
                "phase": "no_matches",
                "status": "no_matches",
                "query": normalized_query,
                "matched_sources": [],
                "results": [],
                "total": 0,
                "matched_source_count": 0,
                "excerpt_count": 0,
                "sources_completed": 0,
                "summary_status": None,
                "expansion_status": None,
                "summary_job": None,
                "expansion_job": None,
                "query_time_ms": int((time.perf_counter() - start_time) * 1000),
            }

        # Step 2: for each matched paper, find best chunks via fast path (on-demand)
        results: List[Dict[str, Any]] = []
        matched_sources = []
        for hit in summary_hits:
            source_hash = _normalize_id(hit.get("source_hash"))
            if not source_hash:
                continue
            matched_sources.append({
                "source_hash": source_hash,
                "source_title": hit.get("source_title", ""),
                "score": float(hit.get("score") or 0.0),
            })
            chunk_results = semantic_source_expansion_service.search_unexpanded_source_fast(
                normalized_query,
                source_hash=source_hash,
                top_k=max(1, top_k // max(1, source_top_k)),
                excerpt_count=excerpt_count,
                excerpt_max_chars=excerpt_max_chars,
            )
            results.extend(chunk_results)

        results.sort(key=lambda item: -float(item.get("score") or 0.0))
        results = results[:top_k]

        return {
            "phase": "completed",
            "status": "completed",
            "query": normalized_query,
            "matched_sources": matched_sources,
            "results": results,
            "total": len(results),
            "matched_source_count": len(matched_sources),
            "excerpt_count": sum(len(r.get("excerpts") or []) for r in results),
            "sources_completed": len(matched_sources),
            "current_source_hash": None,
            "current_source_title": None,
            "is_partial": False,
            "summary_status": None,
            "expansion_status": None,
            "summary_job": None,
            "expansion_job": None,
            "query_time_ms": int((time.perf_counter() - start_time) * 1000),
        }


semantic_search_v2_service = SemanticSearchV2Service()
