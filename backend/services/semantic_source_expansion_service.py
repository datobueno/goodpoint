from __future__ import annotations

from datetime import datetime, timezone
import logging
import threading
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

import numpy as np

from backend.core.config import SEMANTIC_SEARCH_EMBEDDING_MODEL, SEMANTIC_SOURCE_EXPANSION_VERSION
from backend.repositories.semantic_source_expansion_repository import (
    build_empty_expansion_manifest,
    load_expanded_source_state,
    save_expanded_source_state,
)
from backend.repositories.workspace_state import utc_iso_timestamp
from backend.services.embedding_service import get_embedding_service
from backend.services.semantic_chunking_service import semantic_chunking_service
from backend.services.semantic_excerpt_service import semantic_excerpt_service
from backend.services.semantic_lexical_service import semantic_lexical_service
from backend.services.semantic_query_intent_service import semantic_query_intent_service
from backend.services.semantic_source_service import semantic_source_service
from backend.services.semantic_window_index_service import semantic_window_index_service


logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return utc_iso_timestamp(datetime.now(timezone.utc))


def _normalize_id(value: Any) -> str:
    return str(value or "").strip()


class SemanticSourceExpansionService:
    def __init__(self) -> None:
        self._embedding_service = get_embedding_service()
        self._job_lock = threading.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._queue: List[str] = []
        self._queue_meta: Dict[str, Dict[str, Any]] = {}
        self._current_source_hash: Optional[str] = None
        self._active_job_id: Optional[str] = None
        self._worker: Optional[threading.Thread] = None
        self._state_cache: Dict[str, Dict[str, Any]] = {}
        self._fast_path_cache: Dict[str, Dict[str, Any]] = {}

    def enqueue_expand_job(
        self,
        source_hashes: Iterable[str],
        *,
        force_rebuild: bool = False,
        prioritize: bool = False,
    ) -> Dict[str, Any]:
        requested_source_hashes = [_normalize_id(value) for value in source_hashes if _normalize_id(value)]
        statuses = {
            status["source_hash"]: status
            for status in self.list_source_statuses(requested_source_hashes)
        }
        if not requested_source_hashes:
            accepted_at = _utc_now()
            return {
                "job_id": "",
                "status": "completed",
                "job_type": "on_demand",
                "requested_source_count": 0,
                "source_hashes": [],
                "accepted_at": accepted_at,
            }
        job_id = f"semantic-expand-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')[:20]}"
        accepted_at = _utc_now()
        with self._job_lock:
            reusable_job = self._find_covering_job_locked(requested_source_hashes)
            if reusable_job and not force_rebuild:
                return {
                    "job_id": str(reusable_job.get("job_id") or ""),
                    "status": str(reusable_job.get("status") or "queued"),
                    "job_type": str(reusable_job.get("job_type") or "on_demand"),
                    "requested_source_count": len(requested_source_hashes),
                    "source_hashes": list(requested_source_hashes),
                    "accepted_at": str(reusable_job.get("accepted_at") or accepted_at),
                }
            job = {
                "job_id": job_id,
                "status": "queued",
                "job_type": "on_demand",
                "phase": "queued",
                "requested_source_count": len(requested_source_hashes),
                "processed_sources": 0,
                "progress": 0.0,
                "source_hashes": list(requested_source_hashes),
                "pending_source_hashes": list(requested_source_hashes),
                "completed_source_hashes": [],
                "current_source_hash": None,
                "accepted_at": accepted_at,
                "started_at": None,
                "finished_at": None,
                "error": None,
                "result": None,
            }
            self._jobs[job_id] = job
            queueable: List[str] = []
            prepend_queue: List[str] = []
            for source_hash in requested_source_hashes:
                status = statuses.get(source_hash) or {"ready": False}
                if status.get("ready") and not force_rebuild:
                    job["completed_source_hashes"].append(source_hash)
                    if source_hash in job["pending_source_hashes"]:
                        job["pending_source_hashes"].remove(source_hash)
                    continue
                queueable.append(source_hash)
                meta = self._queue_meta.setdefault(
                    source_hash,
                    {
                        "waiter_job_ids": set(),
                        "force_rebuild": False,
                    },
                )
                waiter_ids: Set[str] = meta["waiter_job_ids"]
                waiter_ids.add(job_id)
                meta["force_rebuild"] = bool(meta.get("force_rebuild")) or bool(force_rebuild)
                if source_hash == self._current_source_hash or source_hash in self._queue:
                    continue
                prepend_queue.append(source_hash)
            if prepend_queue:
                if prioritize:
                    self._queue = prepend_queue + self._queue
                else:
                    self._queue.extend(prepend_queue)
            if not queueable:
                job["status"] = "completed"
                job["phase"] = "completed"
                job["progress"] = 1.0
                job["started_at"] = accepted_at
                job["finished_at"] = accepted_at
            self._ensure_worker_locked()

        return {
            "job_id": job_id,
            "status": str(job["status"]),
            "job_type": str(job["job_type"]),
            "requested_source_count": len(requested_source_hashes),
            "source_hashes": list(requested_source_hashes),
            "accepted_at": accepted_at,
        }

    def read_status(self, source_hashes: Optional[Sequence[str]] = None) -> Dict[str, Any]:
        statuses = self.list_source_statuses(source_hashes)
        ready_count = sum(1 for item in statuses if item.get("ready"))
        total = len(statuses)
        active_job = self._get_relevant_job(source_hashes)
        return {
            "expansion_version": SEMANTIC_SOURCE_EXPANSION_VERSION,
            "source_count": total,
            "ready_source_count": ready_count,
            "pending_source_count": max(0, total - ready_count),
            "expand_job": dict(active_job) if active_job else None,
            "sources": statuses,
        }

    def list_source_statuses(self, source_hashes: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
        requested = [_normalize_id(value) for value in (source_hashes or []) if _normalize_id(value)]
        if requested:
            sources = semantic_source_service.list_materialized_sources(requested)
            if not sources:
                sources = [{"pdf_hash": source_hash, "source_id": source_hash, "title": source_hash} for source_hash in requested]
        else:
            sources = semantic_source_service.list_materialized_sources()
        statuses: List[Dict[str, Any]] = []
        for source in sources:
            source_hash = _normalize_id(source.get("pdf_hash") or source.get("source_hash"))
            if not source_hash:
                continue
            manifest = load_expanded_source_state(source_hash)[0]
            statuses.append(
                {
                    "source_hash": source_hash,
                    "source_id": _normalize_id(source.get("source_id")) or _normalize_id(manifest.get("source_id")) or source_hash,
                    "source_title": _normalize_id(source.get("title")) or _normalize_id(manifest.get("source_title")) or source_hash,
                    "ready": bool(manifest.get("ready")),
                    "chunk_count": int(manifest.get("chunk_count") or 0),
                    "window_count": int(manifest.get("window_count") or 0),
                    "last_build_at": manifest.get("last_build_at"),
                }
            )
        statuses.sort(key=lambda item: str(item.get("source_title") or "").casefold())
        return statuses

    def search_expanded_sources(
        self,
        query: str,
        *,
        source_hashes: Sequence[str],
        top_k: int = 10,
        excerpt_count: int = 2,
        excerpt_max_chars: int = 500,
    ) -> List[Dict[str, Any]]:
        query_embedding = np.asarray(self._embedding_service.encode_text(query, normalize=True), dtype=np.float32).reshape(-1)
        query_intent = semantic_query_intent_service.extract_intent(query)
        candidates: List[Dict[str, Any]] = []
        chunk_state_by_id: Dict[str, Dict[str, Any]] = {}
        for source_hash in source_hashes:
            state = self.load_source_state(source_hash)
            if not state.get("ready"):
                continue
            records = state.get("records") or []
            if not records:
                continue
            embeddings = state.get("embeddings")
            if embeddings is None or getattr(embeddings, "shape", (0, 0))[0] == 0:
                continue
            chunk_texts = [
                str((state.get("chunk_by_id") or {}).get(str(record.get("chunk_id") or ""), {}).get("chunk_text") or "")
                for record in records
            ]
            lexical_scores = semantic_lexical_service.score_texts(query, chunk_texts)
            lexical_max = max([score for score in lexical_scores if score > 0.0], default=0.0)
            dense_scores = np.matmul(embeddings, query_embedding)
            per_source: List[Dict[str, Any]] = []
            for index, record in enumerate(records):
                chunk_id = _normalize_id(record.get("chunk_id"))
                if not chunk_id:
                    continue
                lexical_score = float(lexical_scores[index]) if index < len(lexical_scores) else 0.0
                lexical_boost = lexical_score / lexical_max if lexical_max > 0 else 0.0
                combined_score = float(dense_scores[index]) + (0.1 * lexical_boost)
                per_source.append(
                    {
                        "chunk_id": chunk_id,
                        "dense_chunk_score": float(dense_scores[index]),
                        "lexical_chunk_score": lexical_score,
                        "rrf_chunk_score": combined_score,
                    }
                )
                chunk_state_by_id[chunk_id] = state
            per_source.sort(key=lambda item: -float(item.get("rrf_chunk_score") or 0.0))
            candidates.extend(per_source[:3])

        candidates.sort(key=lambda item: -float(item.get("rrf_chunk_score") or 0.0))
        candidates = candidates[: max(1, min(int(top_k), len(candidates)))]
        candidate_windows_by_chunk_id = {
            str(candidate.get("chunk_id") or ""): list(
                (chunk_state_by_id.get(str(candidate.get("chunk_id") or ""), {}) or {}).get("windows_by_chunk_id", {}).get(
                    str(candidate.get("chunk_id") or ""),
                    [],
                )
            )
            for candidate in candidates
            if str(candidate.get("chunk_id") or "")
        }
        excerpt_bundles = semantic_excerpt_service.build_query_aware_excerpts_for_precomputed_windows(
            query=query,
            query_intent=query_intent,
            query_embedding=query_embedding,
            windows_by_chunk_id=candidate_windows_by_chunk_id,
            max_chars=excerpt_max_chars,
            top_n=excerpt_count,
        )
        results: List[Dict[str, Any]] = []
        for candidate in candidates:
            chunk_id = _normalize_id(candidate.get("chunk_id"))
            state = chunk_state_by_id.get(chunk_id) or {}
            chunk = (state.get("chunk_by_id") or {}).get(chunk_id) or {}
            excerpts = (excerpt_bundles.get(chunk_id) or {}).get("excerpts") or []
            if not chunk or not excerpts:
                continue
            results.append(
                {
                    "result_id": chunk_id,
                    "score": float(excerpts[0].get("excerpt_score") or 0.0),
                    "excerpts": excerpts,
                    "chunk_text": None,
                    "source_title": str(chunk.get("source_title") or chunk.get("title") or chunk.get("source_id") or "Unknown"),
                    "location": {
                        "page": chunk.get("page"),
                        "section": chunk.get("section"),
                        "position": chunk.get("position") if isinstance(chunk.get("position"), dict) else {},
                    },
                    "metadata": {
                        "source_id": chunk.get("source_id"),
                        "source_hash": chunk.get("source_hash"),
                        "chunk_id": chunk_id,
                        "title": chunk.get("title"),
                        "section": chunk.get("section"),
                        "page": chunk.get("page"),
                        "chunking_version": chunk.get("chunking_version"),
                        "embedding_model_version": chunk.get("embedding_model_version"),
                    },
                    "debug": None,
                    "confidence_warning": None,
                }
            )
        results.sort(key=lambda item: -float(item.get("score") or 0.0))
        return results[: max(1, min(int(top_k), len(results)))]

    def search_unexpanded_source_fast(
        self,
        query: str,
        *,
        source_hash: str,
        top_k: int = 10,
        excerpt_count: int = 2,
        excerpt_max_chars: int = 500,
    ) -> List[Dict[str, Any]]:
        normalized_source_hash = _normalize_id(source_hash)
        normalized_query = str(query or "").strip()
        if not normalized_source_hash or not normalized_query:
            return []

        cache_key = "|".join(
            [
                normalized_source_hash,
                normalized_query.casefold(),
                str(int(top_k)),
                str(int(excerpt_count)),
                str(int(excerpt_max_chars)),
            ]
        )
        cached = self._fast_path_cache.get(cache_key)
        if cached is not None and float(cached.get("expires_at") or 0.0) > time.monotonic():
            return [dict(item) for item in (cached.get("results") or []) if isinstance(item, dict)]

        source = self._resolve_single_source(normalized_source_hash)
        if not source:
            return []

        started_at = time.perf_counter()
        document = semantic_chunking_service.build_source_document(source)
        document = self._filter_document_sections_for_fast_path(
            query=normalized_query,
            source_hash=normalized_source_hash,
            document=document,
        )
        chunks = semantic_chunking_service.build_semantic_chunks(document)
        if not chunks:
            return []

        chunk_texts = [str(chunk.get("embedded_text") or chunk.get("chunk_text") or "").strip() for chunk in chunks]
        lexical_scores = semantic_lexical_service.score_texts(
            normalized_query,
            chunk_texts,
            cache_key=f"fast-source:{normalized_source_hash}:chunks:{len(chunks)}",
        )
        ranked_positions = self._rank_fast_path_chunk_positions(
            lexical_scores=lexical_scores,
            chunk_count=len(chunks),
        )
        shortlisted_chunks = [chunks[position] for position in ranked_positions if 0 <= position < len(chunks)]
        if not shortlisted_chunks:
            return []

        query_embedding = np.asarray(self._embedding_service.encode_text(normalized_query, normalize=True), dtype=np.float32).reshape(-1)
        query_intent = semantic_query_intent_service.extract_intent(normalized_query)
        shortlisted_texts = [str(chunk.get("embedded_text") or chunk.get("chunk_text") or "").strip() for chunk in shortlisted_chunks]
        chunk_embeddings = (
            self._embedding_service.encode_batch(shortlisted_texts, normalize=True)
            if shortlisted_texts
            else np.array([]).reshape(0, 1024).astype(np.float32)
        )
        if getattr(chunk_embeddings, "shape", (0, 0))[0] == 0:
            return []

        lexical_max = max(
            [
                lexical_scores[position]
                for position in ranked_positions
                if position < len(lexical_scores) and lexical_scores[position] > 0.0
            ],
            default=0.0,
        )
        dense_scores = np.matmul(chunk_embeddings, query_embedding)
        candidate_entries: List[Dict[str, Any]] = []
        windows_by_chunk_id: Dict[str, List[Dict[str, Any]]] = {}
        for shortlist_index, chunk in enumerate(shortlisted_chunks):
            chunk_id = _normalize_id(chunk.get("chunk_id"))
            if not chunk_id:
                continue
            lexical_position = ranked_positions[shortlist_index] if shortlist_index < len(ranked_positions) else -1
            lexical_score = float(lexical_scores[lexical_position]) if 0 <= lexical_position < len(lexical_scores) else 0.0
            lexical_boost = lexical_score / lexical_max if lexical_max > 0 else 0.0
            candidate_entries.append(
                {
                    "chunk_id": chunk_id,
                    "chunk": chunk,
                    "score": float(dense_scores[shortlist_index]) + (0.15 * lexical_boost),
                }
            )
            windows_by_chunk_id[chunk_id] = semantic_window_index_service.build_windows_for_chunk(chunk)

        candidate_entries.sort(key=lambda item: -float(item.get("score") or 0.0))
        candidate_entries = candidate_entries[: max(1, min(int(top_k), 3))]
        results: List[Dict[str, Any]] = []
        for entry in candidate_entries:
            chunk = entry.get("chunk") if isinstance(entry.get("chunk"), dict) else {}
            chunk_id = _normalize_id(entry.get("chunk_id"))
            raw_windows = windows_by_chunk_id.get(chunk_id) or []
            excerpts = self._select_fast_path_excerpts(
                query=normalized_query,
                query_intent=query_intent,
                chunk_score=float(entry.get("score") or 0.0),
                windows=raw_windows,
                top_n=excerpt_count,
                max_chars=excerpt_max_chars,
            )
            if not chunk or not excerpts:
                continue
            results.append(
                {
                    "result_id": chunk_id,
                    "score": float(excerpts[0].get("excerpt_score") or 0.0),
                    "excerpts": excerpts,
                    "chunk_text": None,
                    "source_title": str(chunk.get("source_title") or chunk.get("title") or chunk.get("source_id") or "Unknown"),
                    "location": {
                        "page": chunk.get("page"),
                        "section": chunk.get("section"),
                        "position": chunk.get("position") if isinstance(chunk.get("position"), dict) else {},
                    },
                    "metadata": {
                        "source_id": chunk.get("source_id"),
                        "source_hash": chunk.get("source_hash"),
                        "chunk_id": chunk_id,
                        "title": chunk.get("title"),
                        "section": chunk.get("section"),
                        "page": chunk.get("page"),
                        "chunking_version": chunk.get("chunking_version"),
                        "embedding_model_version": chunk.get("embedding_model_version"),
                        "retrieval_mode": "fast_path",
                    },
                    "debug": None,
                    "confidence_warning": None,
                }
            )

        results.sort(key=lambda item: -float(item.get("score") or 0.0))
        trimmed_results = results[: max(1, min(int(top_k), len(results)))]
        self._fast_path_cache[cache_key] = {
            "expires_at": time.monotonic() + 90.0,
            "results": [dict(item) for item in trimmed_results],
        }
        logger.info(
            "[semantic_expansion_fast] source_hash=%s shortlisted_chunks=%s result_count=%s duration_ms=%s",
            normalized_source_hash,
            len(shortlisted_chunks),
            len(trimmed_results),
            int((time.perf_counter() - started_at) * 1000),
        )
        return trimmed_results

    def load_source_state(self, source_hash: str) -> Dict[str, Any]:
        normalized_hash = _normalize_id(source_hash)
        manifest, chunks, windows, records, embeddings = load_expanded_source_state(normalized_hash)
        cache_key = f"{normalized_hash}:{manifest.get('last_build_at') or ''}:{manifest.get('ready')}"
        cached = self._state_cache.get(normalized_hash)
        if cached is not None and cached.get("_cache_key") == cache_key:
            return cached
        chunk_by_id = {
            _normalize_id(chunk.get("chunk_id")): dict(chunk)
            for chunk in chunks
            if _normalize_id(chunk.get("chunk_id"))
        }
        windows_by_chunk_id: Dict[str, List[Dict[str, Any]]] = {}
        for window in windows:
            chunk_id = _normalize_id(window.get("chunk_id"))
            if not chunk_id:
                continue
            windows_by_chunk_id.setdefault(chunk_id, []).append(dict(window))
        state = {
            "ready": bool(manifest.get("ready")),
            "manifest": manifest,
            "chunks": chunks,
            "chunk_by_id": chunk_by_id,
            "windows": windows,
            "windows_by_chunk_id": windows_by_chunk_id,
            "records": records,
            "embeddings": embeddings.astype(np.float32, copy=False) if hasattr(embeddings, "astype") else embeddings,
            "_cache_key": cache_key,
        }
        self._state_cache[normalized_hash] = state
        return state

    def _ensure_worker_locked(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        worker = threading.Thread(
            target=self._run_worker,
            daemon=True,
            name="semantic-expansion-queue",
        )
        self._worker = worker
        worker.start()

    def _run_worker(self) -> None:
        while True:
            with self._job_lock:
                if not self._queue:
                    self._current_source_hash = None
                    self._active_job_id = None
                    self._worker = None
                    return
                source_hash = self._queue.pop(0)
                meta = dict(self._queue_meta.get(source_hash) or {})
                waiter_job_ids = list(meta.get("waiter_job_ids") or [])
                self._current_source_hash = source_hash
                self._active_job_id = waiter_job_ids[0] if waiter_job_ids else None
                for job_id in waiter_job_ids:
                    current = self._jobs.get(job_id)
                    if not current:
                        continue
                    current["status"] = "running"
                    current["phase"] = "chunking"
                    current["started_at"] = current.get("started_at") or _utc_now()
                    current["current_source_hash"] = source_hash
            try:
                started_at = time.perf_counter()
                source = self._resolve_single_source(source_hash)
                if source:
                    logger.info(
                        "[semantic_expansion] Starting source_hash=%s source_title=%s job_count=%s queue_remaining=%s",
                        source_hash,
                        _normalize_id(source.get("title")) or source_hash,
                        len(waiter_job_ids),
                        len(self._queue),
                    )
                    result = self._expand_source(source)
                    logger.info(
                        "[semantic_expansion] Completed source_hash=%s source_title=%s duration_ms=%s chunk_count=%s window_count=%s",
                        source_hash,
                        _normalize_id(result.get("source_title")) or source_hash,
                        int((time.perf_counter() - started_at) * 1000),
                        int(result.get("chunk_count") or 0),
                        int(result.get("window_count") or 0),
                    )
                    self._handle_success(source_hash, waiter_job_ids, result)
                else:
                    raise ValueError(f"source '{source_hash}' not found")
            except Exception as exc:
                logger.exception("[semantic_expansion] Failed to process %s", source_hash)
                self._handle_failure(source_hash, waiter_job_ids, exc)

    def _expand_source(self, source: Dict[str, Any]) -> Dict[str, Any]:
        source_hash = _normalize_id(source.get("pdf_hash") or source.get("source_hash"))
        document = semantic_chunking_service.build_source_document(source)
        chunks = semantic_chunking_service.build_semantic_chunks(document)
        windows = semantic_window_index_service.build_windows_for_chunks(chunks)
        texts = [str(chunk.get("embedded_text") or chunk.get("chunk_text") or "").strip() for chunk in chunks]
        embeddings = self._embedding_service.encode_batch(texts, normalize=True) if texts else np.array([]).reshape(0, 1024).astype(np.float32)
        records = [
            {
                "chunk_id": chunk.get("chunk_id"),
                "source_id": chunk.get("source_id"),
                "source_hash": chunk.get("source_hash"),
                "position": index,
            }
            for index, chunk in enumerate(chunks)
        ]
        updated_at = _utc_now()
        manifest = build_empty_expansion_manifest(source_hash)
        manifest.update(
            {
                "source_hash": source_hash,
                "source_id": source.get("source_id"),
                "source_title": source.get("title"),
                "ready": bool(chunks and windows and records),
                "chunk_count": len(chunks),
                "window_count": len(windows),
                "last_build_at": updated_at,
                "updated_at": updated_at,
                "embedding_model_version": SEMANTIC_SEARCH_EMBEDDING_MODEL,
            }
        )
        save_expanded_source_state(source_hash, manifest, chunks, windows, records, embeddings)
        self._state_cache.pop(source_hash, None)
        return manifest

    def _handle_success(self, source_hash: str, waiter_job_ids: Sequence[str], result: Dict[str, Any]) -> None:
        with self._job_lock:
            self._queue_meta.pop(source_hash, None)
            self._current_source_hash = None
            for job_id in waiter_job_ids:
                current = self._jobs.get(job_id)
                if not current:
                    continue
                pending = [value for value in current.get("pending_source_hashes") or [] if value != source_hash]
                completed = list(current.get("completed_source_hashes") or [])
                if source_hash not in completed:
                    completed.append(source_hash)
                current["pending_source_hashes"] = pending
                current["completed_source_hashes"] = completed
                current["processed_sources"] = len(completed)
                current["current_source_hash"] = None
                current["result"] = result
                total = max(1, int(current.get("requested_source_count") or 0))
                current["progress"] = len(completed) / total
                if not pending:
                    current["status"] = "completed"
                    current["phase"] = "completed"
                    current["finished_at"] = _utc_now()

    def _handle_failure(self, source_hash: str, waiter_job_ids: Sequence[str], exc: Exception) -> None:
        with self._job_lock:
            self._queue_meta.pop(source_hash, None)
            self._current_source_hash = None
            for job_id in waiter_job_ids:
                current = self._jobs.get(job_id)
                if not current:
                    continue
                current["status"] = "failed"
                current["phase"] = "failed"
                current["current_source_hash"] = None
                current["finished_at"] = _utc_now()
                current["error"] = {
                    "source_hash": source_hash,
                    "message": str(exc),
                }

    def _get_active_or_latest_job(self) -> Optional[Dict[str, Any]]:
        with self._job_lock:
            if self._active_job_id and self._active_job_id in self._jobs:
                return dict(self._jobs[self._active_job_id])
            if not self._jobs:
                return None
            latest_job_id = sorted(self._jobs.keys())[-1]
            return dict(self._jobs[latest_job_id])

    def _job_source_hashes(self, job: Dict[str, Any]) -> Set[str]:
        values = {
            _normalize_id(value)
            for value in (job.get("source_hashes") or [])
            if _normalize_id(value)
        }
        current_source_hash = _normalize_id(job.get("current_source_hash"))
        if current_source_hash:
            values.add(current_source_hash)
        return values

    def _find_covering_job_locked(self, source_hashes: Sequence[str]) -> Optional[Dict[str, Any]]:
        requested = {_normalize_id(value) for value in source_hashes if _normalize_id(value)}
        if not requested:
            return None
        for job_id in sorted(self._jobs.keys(), reverse=True):
            job = self._jobs[job_id]
            if str(job.get("status") or "") not in {"queued", "running"}:
                continue
            if requested.issubset(self._job_source_hashes(job)):
                return dict(job)
        return None

    def _get_relevant_job(self, source_hashes: Optional[Sequence[str]] = None) -> Optional[Dict[str, Any]]:
        requested = {_normalize_id(value) for value in (source_hashes or []) if _normalize_id(value)}
        with self._job_lock:
            if not requested:
                if self._active_job_id and self._active_job_id in self._jobs:
                    return dict(self._jobs[self._active_job_id])
                if not self._jobs:
                    return None
                latest_job_id = sorted(self._jobs.keys())[-1]
                return dict(self._jobs[latest_job_id])

            if self._active_job_id and self._active_job_id in self._jobs:
                active_job = self._jobs[self._active_job_id]
                if requested & self._job_source_hashes(active_job):
                    return dict(active_job)

            for job_id in sorted(self._jobs.keys(), reverse=True):
                job = self._jobs[job_id]
                if requested & self._job_source_hashes(job):
                    return dict(job)
            return None

    def _resolve_single_source(self, source_hash: str) -> Optional[Dict[str, Any]]:
        sources = semantic_source_service.list_materialized_sources([source_hash])
        for source in sources:
            if _normalize_id(source.get("pdf_hash")) == source_hash:
                return source
        return None

    def _select_fast_path_excerpts(
        self,
        *,
        query: str,
        query_intent: Any,
        chunk_score: float,
        windows: Sequence[Dict[str, Any]],
        top_n: int,
        max_chars: int,
    ) -> List[Dict[str, Any]]:
        if not windows:
            return []
        clipped_windows = [
            semantic_window_index_service.clip_window(dict(window), max_chars=max_chars)
            for window in windows
        ]
        clipped_windows = [window for window in clipped_windows if str(window.get("text") or "").strip()]
        if not clipped_windows:
            return []

        lexical_scores = semantic_lexical_service.score_texts(
            query,
            [str(window.get("text") or "") for window in clipped_windows],
        )
        lexical_max = max([score for score in lexical_scores if score > 0.0], default=0.0)
        ranked_windows: List[Dict[str, Any]] = []
        normalized_query = query.casefold()
        for index, window in enumerate(clipped_windows):
            lexical_score = float(lexical_scores[index]) if index < len(lexical_scores) else 0.0
            lexical_boost = lexical_score / lexical_max if lexical_max > 0 else 0.0
            normalized_text = str(window.get("normalized_text") or "")
            cue_features = window.get("cue_features") if isinstance(window.get("cue_features"), dict) else {}
            score = chunk_score
            score += 1.25 * lexical_boost
            if normalized_query and normalized_query in normalized_text:
                score += 1.0
            if bool(cue_features.get("has_worker_anchor")):
                score += 0.35
            if bool(cue_features.get("has_agency_anchor")):
                score += 0.35
            if bool(cue_features.get("has_loss_cue")) and str(getattr(query_intent, "relation_type", "") or "") == "loss_or_reduction":
                score += 0.35
            if bool(cue_features.get("has_control_cue")) and str(getattr(query_intent, "relation_type", "") or "") == "constraint_or_control":
                score += 0.35
            ranked_windows.append(
                {
                    "score": score,
                    "text": str(window.get("text") or ""),
                    "start_char": int(window.get("start_char") or 0),
                    "end_char": int(window.get("end_char") or 0),
                }
            )

        ranked_windows.sort(key=lambda item: (-float(item.get("score") or 0.0), int(item.get("start_char") or 0)))
        excerpts: List[Dict[str, Any]] = []
        selected_ranges: List[tuple[int, int]] = []
        for window in ranked_windows:
            start_char = int(window.get("start_char") or 0)
            end_char = int(window.get("end_char") or 0)
            if any(start_char < existing_end and end_char > existing_start for existing_start, existing_end in selected_ranges):
                continue
            selected_ranges.append((start_char, end_char))
            excerpts.append(
                {
                    "excerpt_text": str(window.get("text") or ""),
                    "excerpt_score": float(window.get("score") or 0.0),
                    "start_char": start_char,
                    "end_char": end_char,
                    "parent_chunk_id": None,
                }
            )
            if len(excerpts) >= max(1, min(int(top_n), 3)):
                break
        excerpts.sort(key=lambda item: (-float(item.get("excerpt_score") or 0.0), int(item.get("start_char") or 0)))
        return excerpts

    def _rank_fast_path_chunk_positions(
        self,
        *,
        lexical_scores: Sequence[float],
        chunk_count: int,
    ) -> List[int]:
        scored_positions = [
            (index, float(score))
            for index, score in enumerate(lexical_scores)
            if float(score) > 0.0
        ]
        if scored_positions:
            scored_positions.sort(key=lambda item: (-item[1], item[0]))
            return [index for index, _score in scored_positions[: min(len(scored_positions), 12)]]
        return list(range(min(chunk_count, 6)))

    def _filter_document_sections_for_fast_path(
        self,
        *,
        query: str,
        source_hash: str,
        document: Dict[str, Any],
    ) -> Dict[str, Any]:
        sections = document.get("sections") if isinstance(document.get("sections"), list) else []
        if len(sections) <= 4:
            return document

        section_texts: List[str] = []
        for section in sections:
            section_title = str(section.get("title") or document.get("title") or "").strip()
            blocks = section.get("blocks") if isinstance(section.get("blocks"), list) else []
            preview_blocks = "\n".join(str(block.get("text") or "").strip() for block in blocks[:4] if str(block.get("text") or "").strip())
            section_texts.append(f"{section_title}\n{preview_blocks}".strip())

        lexical_scores = semantic_lexical_service.score_texts(
            query,
            section_texts,
            cache_key=f"fast-source:{source_hash}:sections:{len(sections)}",
        )
        ranked_positions = [
            index
            for index, score in sorted(
                ((index, float(score)) for index, score in enumerate(lexical_scores)),
                key=lambda item: (-item[1], item[0]),
            )
            if score > 0.0
        ]
        if not ranked_positions:
            ranked_positions = list(range(min(len(sections), 3)))
        ranked_positions = ranked_positions[: min(len(ranked_positions), 4)]
        filtered_sections = [sections[index] for index in ranked_positions if 0 <= index < len(sections)]
        return dict(document, sections=filtered_sections)


semantic_source_expansion_service = SemanticSourceExpansionService()
