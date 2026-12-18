from __future__ import annotations

from difflib import SequenceMatcher
import logging
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Set

import numpy as np

from backend.core.config import (
    SEMANTIC_SEARCH_DEFAULT_EXCERPT_COUNT,
    SEMANTIC_SEARCH_DEFAULT_EXCERPT_MAX_CHARS,
    SEMANTIC_SEARCH_DEFAULT_EXCERPT_MODE,
    SEMANTIC_SEARCH_DEFAULT_INCLUDE_FULL_CHUNK,
    SEMANTIC_SEARCH_DEFAULT_MIN_QUERY_CHARS,
    SEMANTIC_SEARCH_DEFAULT_TOP_K,
    SEMANTIC_SEARCH_DENSE_RETRIEVAL_TOP_K,
    SEMANTIC_SEARCH_FILTER_RETRIEVAL_CEILING,
    SEMANTIC_SEARCH_FILTER_RETRIEVAL_FLOOR,
    SEMANTIC_SEARCH_FILTER_RETRIEVAL_MULTIPLIER,
    SEMANTIC_SEARCH_FUSED_CANDIDATE_TOP_K,
    SEMANTIC_SEARCH_LEXICAL_RETRIEVAL_TOP_K,
    SEMANTIC_SEARCH_LOW_CONFIDENCE_GAP,
    SEMANTIC_SEARCH_LOW_CONFIDENCE_SCORE,
    SEMANTIC_SEARCH_MAX_TOP_K,
    SEMANTIC_SEARCH_MAX_CHUNKS_TO_SCORE,
    SEMANTIC_SEARCH_MAX_WINDOWS_PER_CHUNK,
    SEMANTIC_SEARCH_RRF_K,
)
from backend.core.errors import http_error
from backend.services.embedding_service import get_embedding_service
from backend.services.search_scope_service import search_scope_service
from backend.services.semantic_excerpt_service import semantic_excerpt_service
from backend.services.semantic_index_service import semantic_index_service
from backend.services.semantic_lexical_service import semantic_lexical_service
from backend.services.semantic_query_intent_service import semantic_query_intent_service


logger = logging.getLogger(__name__)

_ALNUM_RE = re.compile(r"[A-Za-zÀ-ÿ0-9]")
_WHITESPACE_RE = re.compile(r"\s+")
_NON_WORD_RE = re.compile(r"\W+")
_DEDUPLICATION_SIMILARITY_THRESHOLD = 0.92
_DEDUPLICATION_MIN_SHARED_CHARS = 80
_DEDUPLICATION_MIN_LENGTH_RATIO = 0.85


class SemanticSearchService:
    def __init__(self) -> None:
        self._embedding_service = get_embedding_service()
        self._index_service = semantic_index_service

    def validate_query(self, query: str) -> str:
        normalized = str(query or "").strip()
        if len(normalized) < SEMANTIC_SEARCH_DEFAULT_MIN_QUERY_CHARS:
            raise http_error(400, "SEMANTIC_QUERY_TOO_SHORT", "La query debe tener suficiente contenido semántico.")
        if not _ALNUM_RE.search(normalized):
            raise http_error(400, "SEMANTIC_QUERY_INVALID", "La query no contiene texto semántico válido.")
        return normalized

    def search_semantic_chunks(
        self,
        query: str,
        *,
        top_k: int = SEMANTIC_SEARCH_DEFAULT_TOP_K,
        scope_keys: Optional[Sequence[str]] = None,
        source_ids: Optional[Sequence[str]] = None,
        include_full_chunk: bool = SEMANTIC_SEARCH_DEFAULT_INCLUDE_FULL_CHUNK,
        excerpt_mode: str = SEMANTIC_SEARCH_DEFAULT_EXCERPT_MODE,
        excerpt_max_chars: int = SEMANTIC_SEARCH_DEFAULT_EXCERPT_MAX_CHARS,
        excerpt_count: int = SEMANTIC_SEARCH_DEFAULT_EXCERPT_COUNT,
        debug_signals: bool = False,
    ) -> Dict[str, Any]:
        normalized_query = self.validate_query(query)
        normalized_scope_keys = self._normalize_folder_scope_keys(scope_keys)
        if not normalized_scope_keys:
            raise http_error(400, "SEMANTIC_SCOPE_REQUIRED", "Selecciona al menos una carpeta para la búsqueda semántica.")
        folder_statuses = self._index_service.list_folder_statuses(normalized_scope_keys)
        not_ready_scopes = [status for status in folder_statuses if not bool(status.get("ready"))]
        if not_ready_scopes:
            labels = ", ".join(str(status.get("label") or status.get("scope_key") or "") for status in not_ready_scopes[:3])
            raise http_error(409, "SEMANTIC_SCOPE_NOT_READY", f"Las carpetas seleccionadas todavía no están indexadas: {labels}.")
        start_time = time.perf_counter()
        timings_ms: Dict[str, int] = {}
        counts: Dict[str, int] = {
            "dense_candidates": 0,
            "lexical_candidates": 0,
            "fused_candidates": 0,
            "chunks_scored": 0,
            "deduplicated_results": 0,
        }

        normalized_top_k = max(1, min(int(top_k), SEMANTIC_SEARCH_MAX_TOP_K))
        step_start = time.perf_counter()
        query_intent = semantic_query_intent_service.extract_intent(normalized_query)
        timings_ms["intent_ms"] = int((time.perf_counter() - step_start) * 1000)
        step_start = time.perf_counter()
        query_embedding = np.asarray(
            self._embedding_service.encode_text(normalized_query, normalize=True),
            dtype=np.float32,
        ).reshape(-1)
        timings_ms["query_embedding_ms"] = int((time.perf_counter() - step_start) * 1000)
        states_by_scope: Dict[str, Dict[str, Any]] = {}
        dense_candidates: List[Dict[str, Any]] = []
        lexical_candidates: List[Dict[str, Any]] = []
        fused_candidates: List[Dict[str, Any]] = []
        chunk_state_by_id: Dict[str, Dict[str, Any]] = {}

        step_start = time.perf_counter()
        allowed_positions_by_scope: Dict[str, Any] = {}
        for scope_key in normalized_scope_keys:
            state = self._index_service.load_scope_state(scope_key)
            states_by_scope[scope_key] = state
            allowed_positions = self._resolve_allowed_positions(
                records=state.get("records") or [],
                scope_keys=None,
                source_ids=source_ids,
            )
            allowed_positions_by_scope[scope_key] = allowed_positions
            scope_dense_candidates = self._collect_dense_candidates_for_state(
                state=state,
                query_embedding=query_embedding,
                allowed_positions=allowed_positions,
                top_k=SEMANTIC_SEARCH_DENSE_RETRIEVAL_TOP_K,
            )
            for candidate in scope_dense_candidates:
                candidate["scope_key"] = scope_key
                chunk_state_by_id[str(candidate.get("chunk_id") or "").strip()] = state
            dense_candidates.extend(scope_dense_candidates)
        timings_ms["dense_retrieval_ms"] = int((time.perf_counter() - step_start) * 1000)
        counts["dense_candidates"] = len(dense_candidates)

        step_start = time.perf_counter()
        for scope_key in normalized_scope_keys:
            state = states_by_scope[scope_key]
            allowed_positions = allowed_positions_by_scope[scope_key]
            scope_lexical_candidates = semantic_lexical_service.get_chunk_scores(
                query=normalized_query,
                state=state,
                allowed_positions=allowed_positions,
                top_k=SEMANTIC_SEARCH_LEXICAL_RETRIEVAL_TOP_K,
            )
            for candidate in scope_lexical_candidates:
                candidate["scope_key"] = scope_key
                chunk_state_by_id[str(candidate.get("chunk_id") or "").strip()] = state
            lexical_candidates.extend(scope_lexical_candidates)
        timings_ms["bm25_retrieval_ms"] = int((time.perf_counter() - step_start) * 1000)
        counts["lexical_candidates"] = len(lexical_candidates)

        step_start = time.perf_counter()
        for scope_key in normalized_scope_keys:
            scope_dense = [candidate for candidate in dense_candidates if str(candidate.get("scope_key") or "") == scope_key]
            scope_lexical = [candidate for candidate in lexical_candidates if str(candidate.get("scope_key") or "") == scope_key]
            scope_fused = self._fuse_candidates(
                dense_candidates=scope_dense,
                lexical_candidates=scope_lexical,
                candidate_limit=SEMANTIC_SEARCH_FUSED_CANDIDATE_TOP_K,
            )
            for candidate in scope_fused:
                candidate["scope_key"] = scope_key
            fused_candidates.extend(scope_fused)
        fused_candidates.sort(
            key=lambda item: (
                -float(item.get("rrf_chunk_score") or 0.0),
                -float(item.get("dense_chunk_score") or 0.0),
                -float(item.get("lexical_chunk_score") or 0.0),
            )
        )
        timings_ms["rrf_ms"] = int((time.perf_counter() - step_start) * 1000)
        counts["fused_candidates"] = len(fused_candidates)

        candidates_to_score = fused_candidates[: max(1, SEMANTIC_SEARCH_MAX_CHUNKS_TO_SCORE)]
        counts["chunks_scored"] = len(candidates_to_score)
        step_start = time.perf_counter()
        candidate_windows_by_chunk_id = {
            str(candidate.get("chunk_id") or "").strip(): list(
                (
                    chunk_state_by_id.get(str(candidate.get("chunk_id") or "").strip(), {}).get("windows_by_chunk_id")
                    if isinstance(chunk_state_by_id.get(str(candidate.get("chunk_id") or "").strip(), {}).get("windows_by_chunk_id"), dict)
                    else {}
                ).get(str(candidate.get("chunk_id") or "").strip(), []) or []
            )
            for candidate in candidates_to_score
            if str(candidate.get("chunk_id") or "").strip()
        }
        timings_ms["candidate_fetch_ms"] = int((time.perf_counter() - step_start) * 1000)
        # Fall back to building windows on-demand from chunk text when pre-computed windows
        # are empty (window embeddings are skipped during ingest; v2 search does the same).
        if not any(candidate_windows_by_chunk_id.values()):
            chunk_by_id = chunk_state_by_id  # already keyed by chunk_id
            for candidate in candidates_to_score:
                chunk_id = str(candidate.get("chunk_id") or "").strip()
                if not chunk_id:
                    continue
                chunk = (chunk_state_by_id.get(chunk_id) or {}).get("chunk_by_id", {})
                if isinstance(chunk, dict):
                    chunk = chunk.get(chunk_id) or {}
                if chunk:
                    from backend.services.semantic_window_index_service import semantic_window_index_service as _winsvc
                    candidate_windows_by_chunk_id[chunk_id] = _winsvc.build_windows_for_chunk(chunk)
        step_start = time.perf_counter()
        excerpt_bundles = semantic_excerpt_service.build_query_aware_excerpts_for_precomputed_windows(
            query=normalized_query,
            query_intent=query_intent,
            query_embedding=query_embedding,
            windows_by_chunk_id=candidate_windows_by_chunk_id,
            max_chars=excerpt_max_chars,
            top_n=excerpt_count,
            max_windows_per_chunk=SEMANTIC_SEARCH_MAX_WINDOWS_PER_CHUNK,
            build_debug=bool(debug_signals),
        )
        timings_ms["excerpt_scoring_ms"] = int((time.perf_counter() - step_start) * 1000)

        results = [
            self.format_semantic_search_result(
                chunk=(
                    (chunk_state_by_id.get(str(candidate.get("chunk_id") or "").strip(), {}) or {}).get("chunk_by_id")
                    if isinstance((chunk_state_by_id.get(str(candidate.get("chunk_id") or "").strip(), {}) or {}).get("chunk_by_id"), dict)
                    else {}
                ).get(str(candidate.get("chunk_id") or "").strip(), {}),
                candidate=candidate,
                query=normalized_query,
                query_intent=query_intent,
                query_embedding=query_embedding,
                include_full_chunk=bool(include_full_chunk),
                excerpt_mode=excerpt_mode,
                excerpt_max_chars=excerpt_max_chars,
                excerpt_count=excerpt_count,
                debug_signals=bool(debug_signals),
                excerpt_bundle=excerpt_bundles.get(str(candidate.get("chunk_id") or "").strip()) or {},
            )
            for candidate in candidates_to_score
        ]
        results = [result for result in results if result]
        step_start = time.perf_counter()
        results.sort(
            key=lambda item: (
                -float(item.get("score") or 0.0),
                -float(item.get("_rrf_chunk_score") or 0.0),
                -float(item.get("_dense_chunk_score") or 0.0),
            )
        )
        results, deduplicated_count = self._deduplicate_ranked_results(results, top_k=normalized_top_k)
        counts["deduplicated_results"] = deduplicated_count
        timings_ms["serialization_ms"] = int((time.perf_counter() - step_start) * 1000)
        warning = self.build_low_confidence_warning([float(result.get("score") or 0.0) for result in results])
        for result in results:
            result["confidence_warning"] = warning
            result.pop("_rrf_chunk_score", None)
            result.pop("_dense_chunk_score", None)
        query_time_ms = int((time.perf_counter() - start_time) * 1000)
        timings_ms["total_ms"] = query_time_ms
        logger.info(
            "[semantic_search] query=%r relation=%s top_k=%d scope_count=%d source_filter_count=%d dense_candidates=%d lexical_candidates=%d fused_candidates=%d chunks_scored=%d results=%d deduplicated=%d index_version=%s time_ms=%d timings=%s top_ids=%s",
            normalized_query,
            query_intent.relation_type,
            normalized_top_k,
            len(scope_keys or []),
            len(source_ids or []),
            counts["dense_candidates"],
            counts["lexical_candidates"],
            counts["fused_candidates"],
            counts["chunks_scored"],
            len(results),
            deduplicated_count,
            ",".join(
                sorted(
                    {
                        str(state.get("active_index_version") or "")
                        for state in states_by_scope.values()
                        if str(state.get("active_index_version") or "")
                    }
                )
            ),
            query_time_ms,
            timings_ms,
            [result.get("result_id") for result in results[:3]],
        )
        return {
            "results": results,
            "total": len(results),
            "index_version": ",".join(
                sorted(
                    {
                        str(state.get("active_index_version") or "")
                        for state in states_by_scope.values()
                        if str(state.get("active_index_version") or "")
                    }
                )
            ),
            "corpus_version": ",".join(
                sorted(
                    {
                        str(state.get("corpus_version") or "")
                        for state in states_by_scope.values()
                        if str(state.get("corpus_version") or "")
                    }
                )
            ),
            "query_time_ms": query_time_ms,
        }

    def build_low_confidence_warning(self, scores: List[float]) -> Optional[str]:
        if not scores:
            return None
        top_score = scores[0]
        second_score = scores[1] if len(scores) > 1 else None
        if top_score < SEMANTIC_SEARCH_LOW_CONFIDENCE_SCORE:
            return "Resultados de baja confianza: los scores semánticos son débiles."
        if second_score is not None and abs(top_score - second_score) < SEMANTIC_SEARCH_LOW_CONFIDENCE_GAP:
            return "Resultados poco diferenciados: la consulta puede ser ambigua."
        return None

    def _normalize_folder_scope_keys(self, scope_keys: Optional[Sequence[str]]) -> List[str]:
        seen: Set[str] = set()
        normalized: List[str] = []
        for raw_scope_key in scope_keys or []:
            scope_key = str(raw_scope_key or "").strip()
            if not scope_key:
                continue
            if not scope_key.startswith("folder:"):
                raise http_error(400, "SEMANTIC_SCOPE_FOLDER_REQUIRED", "La búsqueda semántica requiere scopes de carpeta.")
            if scope_key in seen:
                continue
            seen.add(scope_key)
            normalized.append(scope_key)
        return normalized

    def format_semantic_search_result(
        self,
        *,
        chunk: Dict[str, Any],
        candidate: Dict[str, Any],
        query: str,
        query_intent,
        query_embedding: np.ndarray,
        include_full_chunk: bool,
        excerpt_mode: str,
        excerpt_max_chars: int,
        excerpt_count: int,
        debug_signals: bool,
        excerpt_bundle: Dict[str, Any],
    ) -> Dict[str, Any]:
        source_title = str(chunk.get("source_title") or chunk.get("title") or chunk.get("source_id") or "Unknown").strip() or "Unknown"
        chunk_id = str(chunk.get("chunk_id") or "")
        chunk_text = str(chunk.get("chunk_text") or "")
        if not chunk_id or not chunk_text:
            return {}
        excerpts = excerpt_bundle.get("excerpts") if isinstance(excerpt_bundle.get("excerpts"), list) else []
        best_debug = excerpt_bundle.get("best_debug") if isinstance(excerpt_bundle.get("best_debug"), dict) else {}
        if not excerpts:
            return {}
        result_score = float(excerpts[0].get("excerpt_score") or 0.0)
        metadata = {
            "source_id": chunk.get("source_id"),
            "source_hash": chunk.get("source_hash"),
            "chunk_id": chunk_id,
            "title": chunk.get("title"),
            "section": chunk.get("section"),
            "page": chunk.get("page"),
            "chunking_version": chunk.get("chunking_version"),
            "embedding_model_version": chunk.get("embedding_model_version"),
        }
        return {
            "result_id": chunk_id,
            "score": result_score,
            "excerpts": excerpts,
            "chunk_text": chunk_text if include_full_chunk else None,
            "source_title": source_title,
            "location": {
                "page": chunk.get("page"),
                "section": chunk.get("section"),
                "position": chunk.get("position") if isinstance(chunk.get("position"), dict) else {},
            },
            "metadata": metadata,
            "debug": self._build_result_debug(
                candidate=candidate,
                best_excerpt_debug=best_debug,
                relation_type=query_intent.relation_type,
            ) if debug_signals else None,
            "confidence_warning": None,
            "_rrf_chunk_score": float(candidate.get("rrf_chunk_score") or 0.0),
            "_dense_chunk_score": float(candidate.get("dense_chunk_score") or 0.0),
        }

    def _deduplicate_ranked_results(
        self,
        results: Sequence[Dict[str, Any]],
        *,
        top_k: int,
    ) -> tuple[List[Dict[str, Any]], int]:
        deduplicated: List[Dict[str, Any]] = []
        kept_by_source: Dict[str, List[Dict[str, Any]]] = {}
        skipped_duplicates = 0

        for result in results:
            source_key = self._get_result_source_key(result)
            primary_excerpt = self._get_primary_excerpt_text(result)
            if source_key and primary_excerpt:
                existing_for_source = kept_by_source.setdefault(source_key, [])
                if any(self._are_duplicate_excerpts(primary_excerpt, self._get_primary_excerpt_text(existing)) for existing in existing_for_source):
                    skipped_duplicates += 1
                    continue
                existing_for_source.append(result)
            deduplicated.append(result)
            if len(deduplicated) >= top_k:
                break

        return deduplicated, skipped_duplicates

    def _get_result_source_key(self, result: Dict[str, Any]) -> str:
        metadata = result.get("metadata") if isinstance(result.get("metadata"), dict) else {}
        source_hash = str(metadata.get("source_hash") or "").strip()
        if source_hash:
            return source_hash
        source_id = str(metadata.get("source_id") or "").strip()
        if source_id:
            return source_id
        return ""

    def _get_primary_excerpt_text(self, result: Dict[str, Any]) -> str:
        excerpts = result.get("excerpts") if isinstance(result.get("excerpts"), list) else []
        if not excerpts:
            return ""
        excerpt = excerpts[0] if isinstance(excerpts[0], dict) else {}
        return str(excerpt.get("excerpt_text") or "").strip()

    def _are_duplicate_excerpts(self, left: str, right: str) -> bool:
        normalized_left = self._normalize_excerpt_text(left)
        normalized_right = self._normalize_excerpt_text(right)
        if not normalized_left or not normalized_right:
            return False
        if normalized_left == normalized_right:
            return True

        shorter, longer = sorted((normalized_left, normalized_right), key=len)
        if (
            len(shorter) >= _DEDUPLICATION_MIN_SHARED_CHARS
            and len(shorter) / max(len(longer), 1) >= _DEDUPLICATION_MIN_LENGTH_RATIO
            and shorter in longer
        ):
            return True

        similarity = SequenceMatcher(None, normalized_left, normalized_right).ratio()
        return similarity >= _DEDUPLICATION_SIMILARITY_THRESHOLD

    def _normalize_excerpt_text(self, value: str) -> str:
        lowered = str(value or "").casefold()
        collapsed = _WHITESPACE_RE.sub(" ", lowered).strip()
        return _NON_WORD_RE.sub(" ", collapsed).strip()

    def _build_result_excerpts(
        self,
        *,
        query: str,
        query_intent,
        query_embedding: np.ndarray,
        chunk_id: str,
        chunk_text: str,
        excerpt_mode: str,
        excerpt_max_chars: int,
        excerpt_count: int,
    ) -> Dict[str, Any]:
        if excerpt_mode != "query_aware":
            raise http_error(400, "SEMANTIC_EXCERPT_MODE_UNSUPPORTED", "excerpt_mode no soportado.")
        return semantic_excerpt_service.build_query_aware_excerpts(
            query=query,
            query_intent=query_intent,
            query_embedding=query_embedding,
            chunk_id=chunk_id,
            chunk_text=chunk_text,
            max_chars=excerpt_max_chars,
            top_n=excerpt_count,
        )

    def _build_result_debug(
        self,
        *,
        candidate: Dict[str, Any],
        best_excerpt_debug: Dict[str, Any],
        relation_type: str,
    ) -> Dict[str, Any]:
        return {
            "relation_type": relation_type,
            "dense_chunk_score": float(candidate.get("dense_chunk_score") or 0.0),
            "lexical_chunk_score": float(candidate.get("lexical_chunk_score") or 0.0),
            "rrf_chunk_score": float(candidate.get("rrf_chunk_score") or 0.0),
            "dense_window_score": float(best_excerpt_debug.get("dense_window_score") or 0.0),
            "lexical_overlap_score": float(best_excerpt_debug.get("lexical_overlap_score") or 0.0),
            "required_cue_score": float(best_excerpt_debug.get("required_cue_score") or 0.0),
            "anchor_score": float(best_excerpt_debug.get("anchor_score") or 0.0),
            "opposite_cue_penalty": float(best_excerpt_debug.get("opposite_cue_penalty") or 0.0),
            "missing_relation_penalty": float(best_excerpt_debug.get("missing_relation_penalty") or 0.0),
            "matched_cues": list(best_excerpt_debug.get("matched_cues") or []),
            "opposite_cues": list(best_excerpt_debug.get("opposite_cues") or []),
            "explanation": str(best_excerpt_debug.get("explanation") or ""),
        }

    def _collect_dense_candidates_for_state(
        self,
        *,
        state: Dict[str, Any],
        query_embedding: np.ndarray,
        allowed_positions: Optional[List[int]],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        if allowed_positions is None:
            candidate_records = self._index_service.ann_search_in_state(
                state,
                query_embedding,
                top_k=top_k,
            )
        else:
            candidate_records = self._search_with_filters_in_state(
                state=state,
                query_embedding=query_embedding,
                allowed_positions=allowed_positions,
                top_k=top_k,
            )
        dense_candidates: List[Dict[str, Any]] = []
        for rank, record in enumerate(candidate_records, start=1):
            chunk_id = str(record.get("chunk_id") or "").strip()
            if not chunk_id:
                continue
            dense_candidates.append(
                {
                    "chunk_id": chunk_id,
                    "position": int(record.get("position") or 0),
                    "dense_chunk_score": float(record.get("score") or 0.0),
                    "dense_rank": rank,
                }
            )
        return dense_candidates

    def _fuse_candidates(
        self,
        *,
        dense_candidates: Sequence[Dict[str, Any]],
        lexical_candidates: Sequence[Dict[str, Any]],
        candidate_limit: int,
    ) -> List[Dict[str, Any]]:
        fused: Dict[str, Dict[str, Any]] = {}
        for candidate in dense_candidates:
            chunk_id = str(candidate.get("chunk_id") or "")
            entry = fused.setdefault(
                chunk_id,
                {
                    "chunk_id": chunk_id,
                    "position": candidate.get("position"),
                    "dense_chunk_score": 0.0,
                    "lexical_chunk_score": 0.0,
                    "rrf_chunk_score": 0.0,
                    "dense_rank": None,
                    "lexical_rank": None,
                },
            )
            entry["position"] = candidate.get("position")
            entry["dense_chunk_score"] = float(candidate.get("dense_chunk_score") or 0.0)
            entry["dense_rank"] = int(candidate.get("dense_rank") or 0)
            entry["rrf_chunk_score"] = float(entry.get("rrf_chunk_score") or 0.0) + 1.0 / (SEMANTIC_SEARCH_RRF_K + int(candidate.get("dense_rank") or 0))

        for candidate in lexical_candidates:
            chunk_id = str(candidate.get("chunk_id") or "")
            entry = fused.setdefault(
                chunk_id,
                {
                    "chunk_id": chunk_id,
                    "position": candidate.get("position"),
                    "dense_chunk_score": 0.0,
                    "lexical_chunk_score": 0.0,
                    "rrf_chunk_score": 0.0,
                    "dense_rank": None,
                    "lexical_rank": None,
                },
            )
            entry["position"] = candidate.get("position")
            entry["lexical_chunk_score"] = float(candidate.get("score") or 0.0)
            entry["lexical_rank"] = int(candidate.get("rank") or 0)
            entry["rrf_chunk_score"] = float(entry.get("rrf_chunk_score") or 0.0) + 1.0 / (SEMANTIC_SEARCH_RRF_K + int(candidate.get("rank") or 0))

        ranked = sorted(
            fused.values(),
            key=lambda item: (
                -float(item.get("rrf_chunk_score") or 0.0),
                -float(item.get("dense_chunk_score") or 0.0),
                -float(item.get("lexical_chunk_score") or 0.0),
            ),
        )
        return ranked[: max(1, candidate_limit)]

    def _resolve_allowed_positions(
        self,
        *,
        records: List[Dict[str, Any]],
        scope_keys: Optional[Sequence[str]],
        source_ids: Optional[Sequence[str]],
    ) -> Optional[List[int]]:
        allowed_source_ids: Set[str] = {
            str(value or "").strip()
            for value in (source_ids or [])
            if str(value or "").strip()
        }
        allowed_pdf_hashes: Set[str] = set()
        if scope_keys:
            filters = search_scope_service.resolve_scope_filters(scope_keys)
            allowed_pdf_hashes = set(filters.get("pdf_hashes") or set())

        if not allowed_source_ids and not allowed_pdf_hashes:
            return None

        positions: List[int] = []
        for record in records:
            position = int(record.get("position") or 0)
            record_source_id = str(record.get("source_id") or "").strip()
            record_source_hash = str(record.get("source_hash") or "").strip()
            if allowed_source_ids and record_source_id not in allowed_source_ids and record_source_hash not in allowed_source_ids:
                continue
            if allowed_pdf_hashes and record_source_hash not in allowed_pdf_hashes:
                continue
            positions.append(position)
        return positions

    def _search_with_filters_in_state(
        self,
        *,
        state: Dict[str, Any],
        query_embedding: np.ndarray,
        allowed_positions: List[int],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        if not allowed_positions:
            return []
        if len(allowed_positions) <= SEMANTIC_SEARCH_FILTER_RETRIEVAL_CEILING:
            return self._index_service.exact_search_in_state(
                state,
                query_embedding,
                candidate_positions=allowed_positions,
                top_k=top_k,
            )

        ann_limit = min(
            max(top_k * SEMANTIC_SEARCH_FILTER_RETRIEVAL_MULTIPLIER, SEMANTIC_SEARCH_FILTER_RETRIEVAL_FLOOR),
            SEMANTIC_SEARCH_FILTER_RETRIEVAL_CEILING,
            len(state.get("records") or []),
        )
        allowed_set = set(allowed_positions)
        ann_results = [
            record
            for record in self._index_service.ann_search_in_state(state, query_embedding, top_k=ann_limit)
            if int(record.get("position") or -1) in allowed_set
        ]
        if len(ann_results) >= top_k:
            return ann_results[:top_k]
        return self._index_service.exact_search_in_state(
            state,
            query_embedding,
            candidate_positions=allowed_positions,
            top_k=top_k,
        )


semantic_search_service = SemanticSearchService()
