from __future__ import annotations

import hashlib
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from math import ceil
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set

import numpy as np

from backend.core.config import (
    SEMANTIC_SEARCH_CHUNKING_VERSION,
    SEMANTIC_SEARCH_DEFAULT_HNSW_EF_CONSTRUCTION,
    SEMANTIC_SEARCH_DEFAULT_HNSW_EF_SEARCH,
    SEMANTIC_SEARCH_DEFAULT_HNSW_M,
    SEMANTIC_SEARCH_EMBED_BATCH_SIZE,
    SEMANTIC_SEARCH_EMBEDDING_DIMENSION,
    SEMANTIC_SEARCH_EMBEDDING_MODEL,
    SEMANTIC_SEARCH_WINDOWING_VERSION,
)
from backend.core.errors import http_error
from backend.repositories.semantic_corpus_repository import (
    build_empty_folder_registry,
    load_semantic_corpus,
    load_semantic_corpus_manifest,
    load_semantic_folder_registry,
    save_semantic_corpus,
    save_semantic_folder_registry,
)
from backend.repositories.semantic_index_repository import (
    get_hnsw_index_path,
    load_semantic_embeddings,
    load_semantic_index_manifest,
    load_window_embeddings,
    save_semantic_embeddings,
    save_semantic_index_manifest,
    save_window_embeddings,
)
from backend.repositories.workspace_state import utc_iso_timestamp
from backend.services.embedding_service import get_embedding_service
from backend.services.search_scope_service import search_scope_service
from backend.services.semantic_chunking_service import semantic_chunking_service
from backend.services.semantic_source_service import semantic_source_service
from backend.services.semantic_window_index_service import semantic_window_index_service


logger = logging.getLogger(__name__)

GLOBAL_SCOPE_KEY = "__global__"


def _utc_now() -> str:
    return utc_iso_timestamp(datetime.now(timezone.utc))


def _sha1_short(parts: Sequence[str]) -> str:
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()
    return digest[:16]


class SemanticIndexService:
    def __init__(self) -> None:
        self._embedding_service = get_embedding_service()
        self._build_lock = threading.Lock()
        self._job_lock = threading.Lock()
        self._loaded_state: Optional[Dict[str, Any]] = None
        self._loaded_scope_states: Dict[str, Dict[str, Any]] = {}
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._active_job_id: Optional[str] = None
        self._worker: Optional[threading.Thread] = None
        self._queued_scope_keys: List[str] = []
        self._queued_scope_meta: Dict[str, Dict[str, Any]] = {}
        self._current_scope_key: Optional[str] = None

    def enqueue_ingest_job(
        self,
        source_ids: Optional[Iterable[str]] = None,
        scope_keys: Optional[Iterable[str]] = None,
        *,
        force_rebuild: bool = False,
    ) -> Dict[str, Any]:
        requested_source_ids = [str(value or "").strip() for value in (source_ids or []) if str(value or "").strip()]
        requested_scope_keys = self._normalize_folder_scope_keys(scope_keys)
        job_type = "on_demand" if requested_scope_keys else "prefetch"
        # When no specific folder scope is requested, build a single global index
        # instead of one index per folder (31x redundant work).
        target_scope_keys = requested_scope_keys if requested_scope_keys else [GLOBAL_SCOPE_KEY]
        target_scope_keys = self._dedupe_scope_keys(target_scope_keys)
        requested_source_count = self._count_sources_for_scopes(target_scope_keys)
        job_id = f"semantic-ingest-{uuid.uuid4().hex[:12]}"
        accepted_at = _utc_now()
        with self._job_lock:
            job = {
                "job_id": job_id,
                "status": "queued",
                "phase": "queued",
                "job_type": job_type,
                "force_rebuild": bool(force_rebuild),
                "requested_source_count": requested_source_count,
                "processed_sources": 0,
                "total_sources": requested_source_count,
                "completed_batches": 0,
                "total_batches": 0,
                "progress": 0.0,
                "source_ids": requested_source_ids,
                "scope_keys": list(target_scope_keys),
                "completed_scopes": [],
                "pending_scopes": list(target_scope_keys),
                "current_scope_key": None,
                "device": self._embedding_service.get_device(),
                "accepted_at": accepted_at,
                "started_at": None,
                "finished_at": None,
                "error": None,
                "result": None,
            }
            self._jobs[job_id] = job
            queueable_scope_keys: List[str] = []
            for scope_key in target_scope_keys:
                status = self._read_scope_status(scope_key)
                if status.get("ready") and not force_rebuild:
                    job["completed_scopes"].append(scope_key)
                    if scope_key in job["pending_scopes"]:
                        job["pending_scopes"].remove(scope_key)
                    continue
                queueable_scope_keys.append(scope_key)
                meta = self._queued_scope_meta.setdefault(
                    scope_key,
                    {
                        "waiter_job_ids": set(),
                        "force_rebuild": False,
                    },
                )
                waiter_ids: Set[str] = meta["waiter_job_ids"]
                waiter_ids.add(job_id)
                meta["force_rebuild"] = bool(meta.get("force_rebuild")) or bool(force_rebuild)
                if scope_key == self._current_scope_key:
                    continue
                if scope_key in self._queued_scope_keys:
                    continue
                if job_type == "on_demand":
                    self._queued_scope_keys.insert(0, scope_key)
                else:
                    self._queued_scope_keys.append(scope_key)
                self._update_scope_registry(scope_key, status="queued")

            if not queueable_scope_keys:
                job["status"] = "completed"
                job["phase"] = "completed"
                job["progress"] = 1.0
                job["started_at"] = accepted_at
                job["finished_at"] = accepted_at
            self._ensure_worker_locked()

        manifest = load_semantic_index_manifest()
        return {
            "job_id": job_id,
            "status": str(job["status"]),
            "job_type": job_type,
            "requested_source_count": requested_source_count,
            "scope_keys": list(target_scope_keys),
            "source_ids": requested_source_ids,
            "force_rebuild": bool(force_rebuild),
            "active_index_version": manifest.get("active_index_version") or None,
            "accepted_at": accepted_at,
        }

    def read_index_status(self) -> Dict[str, Any]:
        manifest = load_semantic_index_manifest()
        chunk_count = int(manifest.get("chunk_count") or 0)
        global_ready = bool(manifest.get("ready")) and chunk_count > 0
        active_job = self._get_active_or_latest_job()
        return {
            "ready": global_ready,
            "active_index_version": manifest.get("active_index_version") or None,
            "corpus_version": manifest.get("corpus_version") or None,
            "chunking_version": manifest.get("chunking_version") or None,
            "embedding_model_version": manifest.get("embedding_model_version") or None,
            "chunk_count": chunk_count,
            "source_count": int(manifest.get("source_count") or 0),
            "pending_sources": int(active_job.get("total_sources") or 0) if active_job and active_job.get("status") in {"queued", "running"} else 0,
            "last_build_at": manifest.get("last_build_at"),
            "compute_device": self._embedding_service.get_device(),
            "ingest_job": dict(active_job) if active_job else None,
        }

    def read_job_status(self, job_id: str) -> Dict[str, Any]:
        normalized_job_id = str(job_id or "").strip()
        with self._job_lock:
            job = self._jobs.get(normalized_job_id)
            if not job:
                raise http_error(404, "SEMANTIC_JOB_NOT_FOUND", f"No existe el job '{normalized_job_id}'.")
            return dict(job)

    def list_folder_statuses(self, scope_keys: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
        normalized_scope_keys = self._dedupe_scope_keys(
            self._normalize_folder_scope_keys(scope_keys) if scope_keys else self._list_all_folder_scope_keys()
        )
        registry = load_semantic_folder_registry()
        folders = registry.get("folders") if isinstance(registry.get("folders"), dict) else {}
        statuses: List[Dict[str, Any]] = []
        for scope_key in normalized_scope_keys:
            status = folders.get(scope_key) if isinstance(folders.get(scope_key), dict) else {}
            base = self._build_scope_status(scope_key, status)
            if scope_key == self._current_scope_key and base["status"] in {"queued", "idle"}:
                base["status"] = "running"
            statuses.append(base)
        statuses.sort(key=lambda item: str(item.get("label") or "").casefold())
        return statuses

    def are_scopes_ready(self, scope_keys: Sequence[str]) -> bool:
        statuses = self.list_folder_statuses(scope_keys)
        return bool(statuses) and all(bool(status.get("ready")) for status in statuses)

    def load_scope_state(self, scope_key: str) -> Dict[str, Any]:
        normalized_scope_key = self._normalize_required_folder_scope_key(scope_key)
        manifest = load_semantic_index_manifest(normalized_scope_key)
        active_version = str(manifest.get("active_index_version") or "")
        cached = self._loaded_scope_states.get(normalized_scope_key)
        if (
            cached is not None
            and cached.get("active_index_version") == active_version
            and cached.get("ready") == bool(manifest.get("ready"))
        ):
            return cached

        if not manifest.get("ready"):
            state = {
                "ready": False,
                "scope_key": normalized_scope_key,
                "active_index_version": active_version,
                "corpus_version": manifest.get("corpus_version") or "",
                "windowing_version": "",
                "window_count": 0,
                "records": [],
                "record_by_chunk_id": {},
                "chunks": [],
                "chunk_by_id": {},
                "windows": [],
                "windows_by_chunk_id": {},
                "embeddings": np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32),
                "index": None,
            }
            self._loaded_scope_states[normalized_scope_key] = state
            return state

        records, embeddings = load_semantic_embeddings(normalized_scope_key)
        corpus_manifest, chunks, windows = load_semantic_corpus(normalized_scope_key)
        if len(records) != embeddings.shape[0]:
            raise http_error(500, "SEMANTIC_INDEX_INVALID", f"Los embeddings del scope {normalized_scope_key} están desalineados con sus records.")
        if not self._corpus_windows_ready(corpus_manifest):
            state = {
                "ready": False,
                "scope_key": normalized_scope_key,
                "active_index_version": active_version,
                "corpus_version": corpus_manifest.get("corpus_version") or "",
                "windowing_version": corpus_manifest.get("windowing_version") or "",
                "window_count": int(corpus_manifest.get("window_count") or 0),
                "records": [],
                "record_by_chunk_id": {},
                "chunks": chunks,
                "chunk_by_id": {
                    str(chunk.get("chunk_id") or "").strip(): dict(chunk)
                    for chunk in chunks
                    if str(chunk.get("chunk_id") or "").strip()
                },
                "windows": windows,
                "windows_by_chunk_id": {},
                "embeddings": np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32),
                "index": None,
            }
            self._loaded_scope_states[normalized_scope_key] = state
            return state

        index = self._load_hnsw_index(embeddings.shape[0], scope_key=normalized_scope_key)
        chunk_by_id = {
            str(chunk.get("chunk_id") or "").strip(): dict(chunk)
            for chunk in chunks
            if str(chunk.get("chunk_id") or "").strip()
        }
        windows_by_chunk_id: Dict[str, List[Dict[str, Any]]] = {}
        for window in windows:
            chunk_id = str(window.get("chunk_id") or "").strip()
            if not chunk_id:
                continue
            windows_by_chunk_id.setdefault(chunk_id, []).append(dict(window))

        win_emb_records, win_emb_matrix = load_window_embeddings(normalized_scope_key)
        if win_emb_records and win_emb_matrix.shape[0] > 0:
            win_id_to_vector: Dict[str, np.ndarray] = {
                str(record.get("window_id") or "").strip(): win_emb_matrix[i]
                for i, record in enumerate(win_emb_records)
                if str(record.get("window_id") or "").strip() and i < win_emb_matrix.shape[0]
            }
            for window_list in windows_by_chunk_id.values():
                for window in window_list:
                    window_id = str(window.get("window_id") or "").strip()
                    if window_id in win_id_to_vector:
                        window["embedding"] = win_id_to_vector[window_id]

        for position, record in enumerate(records):
            record["position"] = position

        state = {
            "ready": True,
            "scope_key": normalized_scope_key,
            "active_index_version": active_version,
            "corpus_version": corpus_manifest.get("corpus_version") or "",
            "windowing_version": corpus_manifest.get("windowing_version") or "",
            "window_count": int(corpus_manifest.get("window_count") or 0),
            "records": records,
            "record_by_chunk_id": {
                str(record.get("chunk_id") or "").strip(): dict(record)
                for record in records
                if str(record.get("chunk_id") or "").strip()
            },
            "chunks": chunks,
            "chunk_by_id": chunk_by_id,
            "windows": windows,
            "windows_by_chunk_id": windows_by_chunk_id,
            "embeddings": embeddings.astype(np.float32, copy=False),
            "index": index,
        }
        self._loaded_scope_states[normalized_scope_key] = state
        return state

    def ann_search_in_state(self, state: Dict[str, Any], query_embedding: np.ndarray, *, top_k: int) -> List[Dict[str, Any]]:
        if not state.get("ready") or state.get("index") is None:
            return []
        records = state.get("records") or []
        if not records:
            return []
        limit = min(max(1, top_k), len(records))
        labels, distances = state["index"].knn_query(query_embedding.astype(np.float32), k=limit)
        results: List[Dict[str, Any]] = []
        for label, distance in zip(labels[0], distances[0]):
            if label < 0 or label >= len(records):
                continue
            record = dict(records[int(label)])
            record["score"] = float(1.0 - distance)
            record["position"] = int(label)
            results.append(record)
        return results

    def exact_search_in_state(
        self,
        state: Dict[str, Any],
        query_embedding: np.ndarray,
        *,
        candidate_positions: Optional[List[int]] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        embeddings = state.get("embeddings")
        records = state.get("records") or []
        if embeddings is None or embeddings.shape[0] == 0:
            return []
        if candidate_positions is None:
            positions = np.arange(embeddings.shape[0])
            candidate_embeddings = embeddings
        else:
            if not candidate_positions:
                return []
            positions = np.array(candidate_positions, dtype=np.int32)
            candidate_embeddings = embeddings[positions]

        scores = np.matmul(candidate_embeddings, query_embedding.astype(np.float32))
        ranked = np.argsort(scores)[::-1][: max(1, top_k)]
        results: List[Dict[str, Any]] = []
        for rank_idx in ranked:
            original_position = int(positions[rank_idx])
            record = dict(records[original_position])
            record["score"] = float(scores[rank_idx])
            record["position"] = original_position
            results.append(record)
        return results

    def _run_queue_worker(self) -> None:
        while True:
            with self._job_lock:
                if not self._queued_scope_keys:
                    self._current_scope_key = None
                    self._active_job_id = None
                    self._worker = None
                    return
                scope_key = self._queued_scope_keys.pop(0)
                meta = dict(self._queued_scope_meta.get(scope_key) or {})
                waiter_job_ids = list(meta.get("waiter_job_ids") or [])
                force_rebuild = bool(meta.get("force_rebuild"))
                self._current_scope_key = scope_key
                self._active_job_id = self._pick_active_job_id(waiter_job_ids)
                for job_id in waiter_job_ids:
                    current = self._jobs.get(job_id)
                    if not current:
                        continue
                    current["status"] = "running"
                    current["phase"] = "collecting"
                    current["started_at"] = current.get("started_at") or _utc_now()
                    current["current_scope_key"] = scope_key
                self._update_scope_registry(scope_key, status="running", error=None)

            try:
                with self._build_lock:
                    result = self._ingest_scope(scope_key, force_rebuild=force_rebuild, waiter_job_ids=waiter_job_ids)
                self._handle_scope_success(scope_key, waiter_job_ids, result)
            except Exception as exc:
                logger.exception("[semantic_index] Scope ingest failed: %s", scope_key)
                self._handle_scope_failure(scope_key, waiter_job_ids, exc)

    def _ensure_worker_locked(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        worker = threading.Thread(
            target=self._run_queue_worker,
            daemon=True,
            name="semantic-folder-queue",
        )
        self._worker = worker
        worker.start()

    def _ingest_scope(
        self,
        scope_key: str,
        *,
        force_rebuild: bool,
        waiter_job_ids: Sequence[str],
    ) -> Dict[str, Any]:
        if scope_key == GLOBAL_SCOPE_KEY:
            source_total = len(semantic_source_service.list_materialized_sources())
            result = self._ingest_sources_locked(
                source_ids=None,
                scope_keys=None,
                force_rebuild=force_rebuild,
                storage_scope_key=None,
                progress_callback=lambda payload: self._update_waiter_jobs(waiter_job_ids, scope_key, payload, source_total),
            )
        else:
            source_total = len(
                semantic_source_service.list_materialized_sources_for_scope([scope_key])
            )
            result = self._ingest_sources_locked(
                source_ids=None,
                scope_keys=[scope_key],
                force_rebuild=force_rebuild,
                storage_scope_key=scope_key,
                progress_callback=lambda payload: self._update_waiter_jobs(waiter_job_ids, scope_key, payload, source_total),
            )
        self._update_scope_registry(
            scope_key,
            status="ready",
            ready=True,
            chunk_count=int(result.get("chunk_count") or 0),
            window_count=int(result.get("window_count") or 0),
            source_count=int(result.get("source_count") or 0),
            index_version=str(result.get("index_version") or "") or None,
            corpus_version=str(result.get("corpus_version") or "") or None,
            last_build_at=_utc_now(),
            error=None,
        )
        self._loaded_scope_states.pop(scope_key, None)
        return result

    def _handle_scope_success(self, scope_key: str, waiter_job_ids: Sequence[str], result: Dict[str, Any]) -> None:
        with self._job_lock:
            self._queued_scope_meta.pop(scope_key, None)
            self._current_scope_key = None
            for job_id in waiter_job_ids:
                current = self._jobs.get(job_id)
                if not current:
                    continue
                pending_scopes = [value for value in current.get("pending_scopes") or [] if value != scope_key]
                completed_scopes = list(current.get("completed_scopes") or [])
                if scope_key not in completed_scopes:
                    completed_scopes.append(scope_key)
                current["pending_scopes"] = pending_scopes
                current["completed_scopes"] = completed_scopes
                current["current_scope_key"] = None
                current["result"] = result
                total_scopes = len(current.get("scope_keys") or [])
                current["progress"] = 1.0 if total_scopes <= 0 else len(completed_scopes) / total_scopes
                if not pending_scopes:
                    current["status"] = "completed"
                    current["phase"] = "completed"
                    current["finished_at"] = _utc_now()
                    current["progress"] = 1.0

    def _handle_scope_failure(self, scope_key: str, waiter_job_ids: Sequence[str], exc: Exception) -> None:
        error_payload = self._serialize_job_error(exc)
        self._update_scope_registry(scope_key, status="failed", ready=False, error=error_payload)
        self._loaded_scope_states.pop(scope_key, None)
        with self._job_lock:
            self._queued_scope_meta.pop(scope_key, None)
            self._current_scope_key = None
            for job_id in waiter_job_ids:
                current = self._jobs.get(job_id)
                if not current:
                    continue
                current["status"] = "failed"
                current["phase"] = "failed"
                current["current_scope_key"] = None
                current["finished_at"] = _utc_now()
                current["error"] = error_payload

    def _update_waiter_jobs(
        self,
        waiter_job_ids: Sequence[str],
        scope_key: str,
        payload: Dict[str, Any],
        source_total: int,
    ) -> None:
        with self._job_lock:
            for job_id in waiter_job_ids:
                current = self._jobs.get(job_id)
                if not current:
                    continue
                completed_scopes = list(current.get("completed_scopes") or [])
                scope_count = len(current.get("scope_keys") or [])
                base_progress = (len(completed_scopes) / max(1, scope_count)) if scope_count else 0.0
                scope_progress = float(payload.get("progress") or 0.0)
                blended_progress = min(0.99, base_progress + (scope_progress / max(1, scope_count)))
                current.update(
                    {
                        "phase": payload.get("phase"),
                        "current_scope_key": scope_key,
                        "processed_sources": min(
                            int(current.get("requested_source_count") or 0),
                            len(completed_scopes) * source_total + int(payload.get("processed_sources") or 0),
                        ),
                        "completed_batches": int(payload.get("completed_batches") or current.get("completed_batches") or 0),
                        "total_batches": int(payload.get("total_batches") or current.get("total_batches") or 0),
                        "progress": blended_progress,
                    }
                )

    def _serialize_job_error(self, exc: Exception) -> Dict[str, Any]:
        if hasattr(exc, "status_code") and hasattr(exc, "detail"):
            detail = getattr(exc, "detail")
            if isinstance(detail, dict) and isinstance(detail.get("error"), dict):
                return dict(detail["error"])
        return {
            "code": exc.__class__.__name__,
            "message": str(exc) or "Unexpected ingest failure.",
        }

    def _update_job(self, job_id: str, **fields: Any) -> None:
        with self._job_lock:
            current = self._jobs.get(job_id)
            if not current:
                return
            current.update(fields)

    def _get_active_job_locked(self) -> Optional[Dict[str, Any]]:
        if not self._active_job_id:
            return None
        job = self._jobs.get(self._active_job_id)
        return dict(job) if job else None

    def _get_active_or_latest_job(self) -> Optional[Dict[str, Any]]:
        with self._job_lock:
            active = self._get_active_job_locked()
            if active:
                return active
            if not self._jobs:
                return None
            latest = max(
                self._jobs.values(),
                key=lambda item: str(item.get("accepted_at") or ""),
            )
            return dict(latest)

    def _normalize_folder_scope_keys(self, scope_keys: Optional[Iterable[str]]) -> List[str]:
        normalized: List[str] = []
        for raw_scope_key in scope_keys or []:
            scope_key = str(raw_scope_key or "").strip()
            if not scope_key:
                continue
            if not scope_key.startswith("folder:"):
                continue
            normalized.append(scope_key)
        return normalized

    def _normalize_required_folder_scope_key(self, scope_key: str) -> str:
        normalized = str(scope_key or "").strip()
        if not normalized or not normalized.startswith("folder:"):
            raise http_error(400, "SEMANTIC_SCOPE_FOLDER_REQUIRED", "La búsqueda semántica requiere scopes de carpeta.")
        return normalized

    def _dedupe_scope_keys(self, scope_keys: Sequence[str]) -> List[str]:
        seen: Set[str] = set()
        ordered: List[str] = []
        for scope_key in scope_keys:
            normalized = scope_key if scope_key == GLOBAL_SCOPE_KEY else self._normalize_required_folder_scope_key(scope_key)
            if normalized in seen:
                continue
            seen.add(normalized)
            ordered.append(normalized)
        return ordered

    def _list_all_folder_scope_keys(self) -> List[str]:
        scopes = search_scope_service.list_scopes(scope_types=["folder"], limit=500)
        return self._dedupe_scope_keys(
            [
                str(scope.get("key") or "").strip()
                for scope in scopes
                if str(scope.get("key") or "").strip().startswith("folder:")
            ]
        )

    def _lookup_scope_label(self, scope_key: str) -> str:
        for scope in search_scope_service.list_scopes(scope_types=["folder"], limit=500):
            if str(scope.get("key") or "").strip() == scope_key:
                return str(scope.get("label") or scope_key)
        return scope_key

    def _read_scope_status(self, scope_key: str) -> Dict[str, Any]:
        if scope_key == GLOBAL_SCOPE_KEY:
            manifest = load_semantic_index_manifest()
            chunk_count = int(manifest.get("chunk_count") or 0)
            return {"ready": bool(manifest.get("ready")) and chunk_count > 0}
        registry = load_semantic_folder_registry()
        folders = registry.get("folders") if isinstance(registry.get("folders"), dict) else {}
        raw = folders.get(scope_key) if isinstance(folders.get(scope_key), dict) else {}
        return self._build_scope_status(scope_key, raw)

    def _build_scope_status(self, scope_key: str, raw: Dict[str, Any]) -> Dict[str, Any]:
        status = str(raw.get("status") or "idle")
        chunk_count = int(raw.get("chunk_count") or 0)
        window_count = int(raw.get("window_count") or 0)
        ready = bool(raw.get("ready")) or (status == "ready" and chunk_count > 0)
        return {
            "scope_key": scope_key,
            "label": str(raw.get("label") or self._lookup_scope_label(scope_key)),
            "status": "ready" if ready else status,
            "ready": ready,
            "chunk_count": chunk_count,
            "window_count": int(raw.get("window_count") or 0),
            "source_count": int(raw.get("source_count") or 0),
            "index_version": raw.get("index_version") or None,
            "corpus_version": raw.get("corpus_version") or None,
            "last_build_at": raw.get("last_build_at"),
            "error": raw.get("error") if isinstance(raw.get("error"), dict) else None,
        }

    def _update_scope_registry(self, scope_key: str, **fields: Any) -> None:
        registry = load_semantic_folder_registry()
        folders = registry.get("folders") if isinstance(registry.get("folders"), dict) else {}
        current = dict(folders.get(scope_key) or {})
        current.update(fields)
        status = str(current.get("status") or "")
        if status in {"queued", "running", "failed", "idle"} and "ready" not in fields:
            current["ready"] = False
        current["scope_key"] = scope_key
        current["label"] = str(current.get("label") or self._lookup_scope_label(scope_key))
        current["updated_at"] = _utc_now()
        folders[scope_key] = current
        registry["folders"] = folders
        registry["updated_at"] = _utc_now()
        save_semantic_folder_registry(registry)

    def _count_sources_for_scopes(self, scope_keys: Sequence[str]) -> int:
        if GLOBAL_SCOPE_KEY in scope_keys:
            return len(semantic_source_service.list_materialized_sources())
        total = 0
        for scope_key in scope_keys:
            total += len(semantic_source_service.list_materialized_sources_for_scope([scope_key]))
        return total

    def _pick_active_job_id(self, waiter_job_ids: Sequence[str]) -> Optional[str]:
        prioritized = sorted(
            waiter_job_ids,
            key=lambda job_id: 0 if str((self._jobs.get(job_id) or {}).get("job_type") or "") == "on_demand" else 1,
        )
        return prioritized[0] if prioritized else None

    def _resolve_requested_sources(
        self,
        *,
        source_ids: Optional[Iterable[str]],
        scope_keys: Optional[Iterable[str]],
    ) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        all_materialized_sources = semantic_source_service.list_materialized_sources(None)
        requested_sources = all_materialized_sources
        if scope_keys:
            requested_sources = semantic_source_service.list_materialized_sources_for_scope(
                source_ids=source_ids,
                scope_keys=scope_keys,
            )
        elif source_ids:
            requested_sources = semantic_source_service.list_materialized_sources(source_ids)
        if scope_keys and not requested_sources:
            raise http_error(404, "SEMANTIC_SCOPE_EMPTY", "El scope solicitado no tiene PDFs materializados disponibles para indexar.")
        if source_ids and not requested_sources:
            raise http_error(404, "SEMANTIC_SOURCE_NOT_FOUND", "No se encontraron fuentes materializadas para los source_ids solicitados.")
        return all_materialized_sources, requested_sources

    def load_active_state(self) -> Dict[str, Any]:
        manifest = load_semantic_index_manifest()
        active_version = str(manifest.get("active_index_version") or "")
        if (
            self._loaded_state is not None
            and self._loaded_state.get("active_index_version") == active_version
            and self._loaded_state.get("ready") == bool(manifest.get("ready"))
        ):
            return self._loaded_state

        if not manifest.get("ready"):
            self._loaded_state = {
                "ready": False,
                "active_index_version": active_version,
                "corpus_version": manifest.get("corpus_version") or "",
                "windowing_version": "",
                "window_count": 0,
                "records": [],
                "record_by_chunk_id": {},
                "chunks": [],
                "chunk_by_id": {},
                "windows": [],
                "windows_by_chunk_id": {},
                "embeddings": np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32),
                "index": None,
            }
            return self._loaded_state

        records, embeddings = load_semantic_embeddings()
        corpus_manifest, chunks, windows = load_semantic_corpus()
        if len(records) != embeddings.shape[0]:
            raise http_error(500, "SEMANTIC_INDEX_INVALID", "Los embeddings semánticos están desalineados con sus records.")
        if not self._corpus_windows_ready(corpus_manifest):
            self._loaded_state = {
                "ready": False,
                "active_index_version": active_version,
                "corpus_version": corpus_manifest.get("corpus_version") or "",
                "windowing_version": corpus_manifest.get("windowing_version") or "",
                "window_count": int(corpus_manifest.get("window_count") or 0),
                "records": [],
                "record_by_chunk_id": {},
                "chunks": chunks,
                "chunk_by_id": {
                    str(chunk.get("chunk_id") or "").strip(): dict(chunk)
                    for chunk in chunks
                    if str(chunk.get("chunk_id") or "").strip()
                },
                "windows": windows,
                "windows_by_chunk_id": {},
                "embeddings": np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32),
                "index": None,
            }
            return self._loaded_state

        index = self._load_hnsw_index(embeddings.shape[0])
        chunk_by_id = {
            str(chunk.get("chunk_id") or "").strip(): dict(chunk)
            for chunk in chunks
            if str(chunk.get("chunk_id") or "").strip()
        }
        windows_by_chunk_id: Dict[str, List[Dict[str, Any]]] = {}
        for window in windows:
            chunk_id = str(window.get("chunk_id") or "").strip()
            if not chunk_id:
                continue
            windows_by_chunk_id.setdefault(chunk_id, []).append(dict(window))
        for position, record in enumerate(records):
            record["position"] = position

        self._loaded_state = {
            "ready": True,
            "active_index_version": active_version,
            "corpus_version": corpus_manifest.get("corpus_version") or "",
            "windowing_version": corpus_manifest.get("windowing_version") or "",
            "window_count": int(corpus_manifest.get("window_count") or 0),
            "records": records,
            "record_by_chunk_id": {
                str(record.get("chunk_id") or "").strip(): dict(record)
                for record in records
                if str(record.get("chunk_id") or "").strip()
            },
            "chunks": chunks,
            "chunk_by_id": chunk_by_id,
            "windows": windows,
            "windows_by_chunk_id": windows_by_chunk_id,
            "embeddings": embeddings.astype(np.float32, copy=False),
            "index": index,
        }
        return self._loaded_state

    def exact_search(
        self,
        query_embedding: np.ndarray,
        *,
        candidate_positions: Optional[List[int]] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        state = self.load_active_state()
        embeddings = state.get("embeddings")
        records = state.get("records") or []
        if embeddings is None or embeddings.shape[0] == 0:
            return []

        if candidate_positions is None:
            positions = np.arange(embeddings.shape[0])
            candidate_embeddings = embeddings
        else:
            if not candidate_positions:
                return []
            positions = np.array(candidate_positions, dtype=np.int32)
            candidate_embeddings = embeddings[positions]

        scores = np.matmul(candidate_embeddings, query_embedding.astype(np.float32))
        ranked = np.argsort(scores)[::-1][: max(1, top_k)]
        results: List[Dict[str, Any]] = []
        for rank_idx in ranked:
            original_position = int(positions[rank_idx])
            record = dict(records[original_position])
            record["score"] = float(scores[rank_idx])
            record["position"] = original_position
            results.append(record)
        return results

    def ann_search(self, query_embedding: np.ndarray, *, top_k: int) -> List[Dict[str, Any]]:
        state = self.load_active_state()
        if not state.get("ready") or state.get("index") is None:
            return []
        records = state.get("records") or []
        if not records:
            return []

        limit = min(max(1, top_k), len(records))
        labels, distances = state["index"].knn_query(query_embedding.astype(np.float32), k=limit)
        results: List[Dict[str, Any]] = []
        for label, distance in zip(labels[0], distances[0]):
            if label < 0 or label >= len(records):
                continue
            record = dict(records[int(label)])
            record["score"] = float(1.0 - distance)
            record["position"] = int(label)
            results.append(record)
        return results

    def _ingest_sources_locked(
        self,
        *,
        source_ids: Optional[Iterable[str]],
        scope_keys: Optional[Iterable[str]],
        force_rebuild: bool,
        storage_scope_key: Optional[str] = None,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        all_materialized_sources, requested_sources = self._resolve_requested_sources(
            source_ids=source_ids,
            scope_keys=scope_keys,
        )

        current_sources = requested_sources if force_rebuild else all_materialized_sources
        total_sources = len(requested_sources)
        if progress_callback is not None:
            progress_callback(
                {
                    "phase": "chunking",
                    "requested_source_count": total_sources,
                    "total_sources": total_sources,
                    "processed_sources": 0,
                    "completed_batches": 0,
                    "total_batches": 0,
                    "progress": 0.05,
                }
            )

        previous_manifest, previous_chunks, previous_windows = load_semantic_corpus(storage_scope_key)
        if force_rebuild:
            previous_manifest = {
                "corpus_version": "",
                "chunking_version": SEMANTIC_SEARCH_CHUNKING_VERSION,
                "windowing_version": SEMANTIC_SEARCH_WINDOWING_VERSION,
                "source_count": 0,
                "chunk_count": 0,
                "window_count": 0,
                "sources": [],
                "updated_at": None,
            }
            previous_chunks = []
            previous_windows = []
        previous_sources = {
            str(source.get("source_id") or "").strip(): dict(source)
            for source in previous_manifest.get("sources", [])
            if str(source.get("source_id") or "").strip()
        }
        changed_source_ids = set()
        skipped_sources = 0

        current_source_ids = {str(source.get("source_id") or "").strip() for source in current_sources}
        removed_source_ids = set()
        if not source_ids and not scope_keys:
            removed_source_ids = set(previous_sources.keys()) - current_source_ids

        changed_chunks: List[Dict[str, Any]] = []
        changed_windows: List[Dict[str, Any]] = []
        for index, source in enumerate(requested_sources, start=1):
            source_id = str(source.get("source_id") or "").strip()
            previous_source = previous_sources.get(source_id)
            if not force_rebuild and previous_source and previous_source.get("source_hash") == source.get("source_hash"):
                skipped_sources += 1
                if progress_callback is not None:
                    progress_callback(
                        {
                            "phase": "chunking",
                            "processed_sources": index,
                            "progress": 0.05 + (0.20 * index / max(1, total_sources)),
                        }
                    )
                continue
            changed_source_ids.add(source_id)
            source_document = semantic_chunking_service.build_source_document(source)
            source_chunks = semantic_chunking_service.build_semantic_chunks(source_document)
            changed_chunks.extend(source_chunks)
            changed_windows.extend(semantic_window_index_service.build_windows_for_chunks(source_chunks))
            if progress_callback is not None:
                progress_callback(
                    {
                        "phase": "chunking",
                        "processed_sources": index,
                        "progress": 0.05 + (0.20 * index / max(1, total_sources)),
                    }
                )

        retained_chunks: List[Dict[str, Any]] = []
        retained_windows: List[Dict[str, Any]] = []
        if not force_rebuild:
            retained_chunks = [
                dict(chunk)
                for chunk in previous_chunks
                if str(chunk.get("source_id") or "").strip() not in changed_source_ids
                and str(chunk.get("source_id") or "").strip() not in removed_source_ids
            ]
            retained_windows = [
                dict(window)
                for window in previous_windows
                if str(window.get("source_id") or "").strip() not in changed_source_ids
                and str(window.get("source_id") or "").strip() not in removed_source_ids
            ]
        all_chunks = retained_chunks + changed_chunks
        all_windows = retained_windows + changed_windows
        all_chunks.sort(
            key=lambda item: (
                str(item.get("source_id") or ""),
                int(item.get("page") or 0),
                int((item.get("position") or {}).get("start_block_index") or 0),
                str(item.get("chunk_id") or ""),
            )
        )
        all_windows.sort(
            key=lambda item: (
                str(item.get("chunk_id") or ""),
                int(item.get("start_char") or 0),
                int(item.get("end_char") or 0),
                str(item.get("window_id") or ""),
            )
        )

        corpus_version = _sha1_short(
            [
                f"{source['source_id']}:{source['source_hash']}"
                for source in current_sources
            ]
            + [str(len(all_chunks))]
        )
        corpus_manifest = {
            "corpus_version": corpus_version,
            "chunking_version": SEMANTIC_SEARCH_CHUNKING_VERSION,
            "windowing_version": SEMANTIC_SEARCH_WINDOWING_VERSION,
            "source_count": len(current_sources),
            "chunk_count": len(all_chunks),
            "window_count": len(all_windows),
            "sources": current_sources,
            "updated_at": _utc_now(),
        }

        if force_rebuild:
            records = []
            matrix = np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
        else:
            records, matrix = load_semantic_embeddings(storage_scope_key)
        existing_vectors = {
            str(record.get("chunk_id") or "").strip(): matrix[index]
            for index, record in enumerate(records)
            if str(record.get("chunk_id") or "").strip() and index < matrix.shape[0]
        }
        target_chunks = [dict(chunk) for chunk in all_chunks]
        target_chunk_ids = {str(chunk.get("chunk_id") or "").strip() for chunk in target_chunks}

        texts_to_encode: List[str] = []
        chunk_ids_to_encode: List[str] = []
        for chunk in target_chunks:
            chunk_id = str(chunk.get("chunk_id") or "").strip()
            if not chunk_id:
                continue
            if chunk_id in existing_vectors:
                continue
            texts_to_encode.append(str(chunk.get("embedded_text") or chunk.get("chunk_text") or ""))
            chunk_ids_to_encode.append(chunk_id)

        if texts_to_encode:
            total_batches = ceil(len(texts_to_encode) / SEMANTIC_SEARCH_EMBED_BATCH_SIZE)
            if progress_callback is not None:
                progress_callback(
                    {
                        "phase": "embedding",
                        "completed_batches": 0,
                        "total_batches": total_batches,
                        "progress": 0.30,
                    }
                )
            new_embeddings = self._embedding_service.encode_batch(
                texts_to_encode,
                normalize=True,
                progress_callback=lambda done, total: self._handle_embedding_progress(
                    done=done,
                    total=total,
                    total_sources=total_sources,
                    progress_callback=progress_callback,
                ),
            )
            if new_embeddings.ndim == 1:
                new_embeddings = new_embeddings.reshape(1, -1)
            for chunk_id, vector in zip(chunk_ids_to_encode, new_embeddings):
                existing_vectors[chunk_id] = np.asarray(vector, dtype=np.float32)

        ordered_records: List[Dict[str, Any]] = []
        ordered_embeddings: List[np.ndarray] = []
        for chunk in target_chunks:
            chunk_id = str(chunk.get("chunk_id") or "").strip()
            if not chunk_id:
                continue
            vector = existing_vectors.get(chunk_id)
            if vector is None:
                logger.warning("[semantic_index] Missing embedding for chunk %s", chunk_id)
                continue
            ordered_records.append(
                {
                    "chunk_id": chunk_id,
                    "source_id": chunk.get("source_id"),
                    "source_hash": chunk.get("source_hash"),
                    "page": chunk.get("page"),
                    "section": chunk.get("section"),
                    "embedding_model_version": chunk.get("embedding_model_version") or SEMANTIC_SEARCH_EMBEDDING_MODEL,
                    "chunking_version": chunk.get("chunking_version") or SEMANTIC_SEARCH_CHUNKING_VERSION,
                }
            )
            ordered_embeddings.append(np.asarray(vector, dtype=np.float32))

        embeddings_matrix = (
            np.vstack(ordered_embeddings).astype(np.float32)
            if ordered_embeddings
            else np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
        )
        save_semantic_embeddings(ordered_records, embeddings_matrix, storage_scope_key)

        index_version = _sha1_short(
            [
                corpus_version,
                SEMANTIC_SEARCH_EMBEDDING_MODEL,
                SEMANTIC_SEARCH_CHUNKING_VERSION,
                str(len(ordered_records)),
            ]
        )
        ready = len(ordered_records) > 0
        if ready:
            if progress_callback is not None:
                progress_callback(
                    {
                        "phase": "building_index",
                        "progress": 0.92,
                    }
                )
            self._build_hnsw_index(embeddings_matrix, scope_key=storage_scope_key)
        elif os.path.exists(get_hnsw_index_path(storage_scope_key)):
            try:
                os.remove(get_hnsw_index_path(storage_scope_key))
            except OSError:
                logger.warning("[semantic_index] Could not remove stale HNSW index artifact")

        save_semantic_corpus(corpus_manifest, all_chunks, all_windows, storage_scope_key)

        # Window embeddings are skipped: v2 search (GlobalSearchPanel) builds windows
        # on-demand from chunk text at query time via semantic_source_expansion_service.
        # Pre-computing 81k+ window embeddings was ~17x the chunk embedding work with no benefit.
        save_window_embeddings(
            [],
            np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32),
            storage_scope_key,
        )

        index_manifest = {
            "ready": ready,
            "active_index_version": index_version if ready else "",
            "corpus_version": corpus_version,
            "chunking_version": SEMANTIC_SEARCH_CHUNKING_VERSION,
            "embedding_model_version": SEMANTIC_SEARCH_EMBEDDING_MODEL,
            "chunk_count": len(ordered_records),
            "source_count": len(current_sources),
            "pending_sources": 0,
            "last_build_at": _utc_now(),
        }
        save_semantic_index_manifest(index_manifest, storage_scope_key)
        if storage_scope_key:
            self._loaded_scope_states.pop(storage_scope_key, None)
            self.load_scope_state(storage_scope_key)
        else:
            self._loaded_state = None
            self.load_active_state()
        if progress_callback is not None:
            progress_callback(
                {
                    "phase": "finalizing",
                    "progress": 0.98,
                }
            )

        return {
            "job_id": f"semantic-ingest-{index_version or corpus_version or 'empty'}",
            "queued_sources": len(requested_sources) - skipped_sources,
            "skipped_sources": skipped_sources,
            "chunking_version": SEMANTIC_SEARCH_CHUNKING_VERSION,
            "corpus_version": corpus_version,
            "index_version": index_version if ready else "",
            "source_count": len(current_sources),
            "chunk_count": len(ordered_records),
            "window_count": len(all_windows),
        }

    def _corpus_windows_ready(self, corpus_manifest: Dict[str, Any]) -> bool:
        # Windows are now built on-demand at query time — precomputed windows are not required.
        return True

    def _handle_embedding_progress(
        self,
        *,
        done: int,
        total: int,
        total_sources: int,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]],
    ) -> None:
        if progress_callback is None:
            return
        total_batches = ceil(total / max(1, SEMANTIC_SEARCH_EMBED_BATCH_SIZE))
        completed_batches = ceil(done / max(1, SEMANTIC_SEARCH_EMBED_BATCH_SIZE))
        progress = 0.30 + (0.60 * done / max(1, total))
        progress_callback(
            {
                "phase": "embedding",
                "total_sources": total_sources,
                "completed_batches": completed_batches,
                "total_batches": total_batches,
                "progress": min(progress, 0.90),
            }
        )

    def _build_hnsw_index(self, embeddings: np.ndarray, *, scope_key: Optional[str] = None) -> None:
        if embeddings.shape[0] == 0:
            return
        hnswlib = self._import_hnswlib()
        index = hnswlib.Index(space="cosine", dim=SEMANTIC_SEARCH_EMBEDDING_DIMENSION)
        index.init_index(
            max_elements=int(embeddings.shape[0]),
            ef_construction=SEMANTIC_SEARCH_DEFAULT_HNSW_EF_CONSTRUCTION,
            M=SEMANTIC_SEARCH_DEFAULT_HNSW_M,
        )
        labels = np.arange(embeddings.shape[0])
        index.add_items(embeddings, labels)
        index.set_ef(SEMANTIC_SEARCH_DEFAULT_HNSW_EF_SEARCH)
        index.save_index(get_hnsw_index_path(scope_key))

    def _load_hnsw_index(self, count: int, *, scope_key: Optional[str] = None):
        if count <= 0:
            return None
        path = get_hnsw_index_path(scope_key)
        if not os.path.exists(path):
            raise http_error(500, "SEMANTIC_INDEX_MISSING", "El artefacto ANN no existe.")
        hnswlib = self._import_hnswlib()
        index = hnswlib.Index(space="cosine", dim=SEMANTIC_SEARCH_EMBEDDING_DIMENSION)
        index.load_index(path, max_elements=count)
        index.set_ef(SEMANTIC_SEARCH_DEFAULT_HNSW_EF_SEARCH)
        return index

    def _import_hnswlib(self):
        try:
            import hnswlib  # type: ignore
        except ImportError as exc:
            raise http_error(
                503,
                "SEMANTIC_ANN_DEPENDENCY_MISSING",
                "La dependencia `hnswlib` no está instalada en el entorno backend.",
            ) from exc
        return hnswlib


semantic_index_service = SemanticIndexService()
