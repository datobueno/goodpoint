from __future__ import annotations

from datetime import datetime, timezone
import logging
import threading
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

import numpy as np

from backend.core.config import (
    SEMANTIC_SEARCH_EMBEDDING_DIMENSION,
    SEMANTIC_SEARCH_EMBEDDING_MODEL,
    SEMANTIC_SOURCE_SUMMARY_VERSION,
)
from backend.repositories.semantic_source_summary_repository import (
    load_summary_manifest,
    load_summary_records,
    save_source_summaries,
)
from backend.repositories.workspace_state import utc_iso_timestamp
from backend.services.embedding_service import get_embedding_service
from backend.services.search_scope_service import search_scope_service
from backend.services.semantic_source_service import semantic_source_service
from backend.services.structured_source_parser_service import structured_source_parser_service
from backend.services.semantic_lexical_service import semantic_lexical_service


logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return utc_iso_timestamp(datetime.now(timezone.utc))


def _normalize_id(value: Any) -> str:
    return str(value or "").strip()


class SemanticSourceSummaryService:
    def __init__(self) -> None:
        self._embedding_service = get_embedding_service()
        self._job_lock = threading.Lock()
        self._summary_cache_lock = threading.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._queue: List[str] = []
        self._queue_meta: Dict[str, Dict[str, Any]] = {}
        self._current_source_hash: Optional[str] = None
        self._active_job_id: Optional[str] = None
        self._worker: Optional[threading.Thread] = None
        self._summary_snapshot: Optional[Dict[str, Any]] = None

    def enqueue_ingest_job(
        self,
        source_ids: Optional[Iterable[str]] = None,
        scope_keys: Optional[Iterable[str]] = None,
        *,
        force_rebuild: bool = False,
    ) -> Dict[str, Any]:
        sources = self._resolve_sources(source_ids=source_ids, scope_keys=scope_keys)
        requested_source_hashes = [_normalize_id(source.get("pdf_hash")) for source in sources if _normalize_id(source.get("pdf_hash"))]
        job_id = f"semantic-summary-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')[:20]}"
        accepted_at = _utc_now()
        current_statuses = {
            status["source_hash"]: status
            for status in self.list_source_statuses(requested_source_hashes)
        }

        with self._job_lock:
            job = {
                "job_id": job_id,
                "status": "queued",
                "job_type": "on_demand" if scope_keys or source_ids else "prefetch",
                "phase": "queued",
                "requested_source_count": len(requested_source_hashes),
                "processed_sources": 0,
                "progress": 0.0,
                "source_hashes": list(requested_source_hashes),
                "scope_keys": [_normalize_id(value) for value in (scope_keys or []) if _normalize_id(value)],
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
            for source_hash in requested_source_hashes:
                status = current_statuses.get(source_hash) or {"ready": False}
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
                self._queue.append(source_hash)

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
            "scope_keys": list(job["scope_keys"]),
            "accepted_at": accepted_at,
        }

    def read_status(self, source_hashes: Optional[Sequence[str]] = None) -> Dict[str, Any]:
        return self.read_status_for_sources(source_hashes=source_hashes, sources=None)

    def read_status_for_sources(
        self,
        *,
        source_hashes: Optional[Sequence[str]] = None,
        sources: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        snapshot = self._get_summary_snapshot()
        manifest = dict(snapshot.get("manifest") or {})
        records = snapshot.get("records") if isinstance(snapshot.get("records"), list) else []
        statuses = self.list_source_statuses(source_hashes, sources=sources)
        active_job = self._get_active_or_latest_job()
        requested_total = len(source_hashes or []) or len(records)
        ready_count = sum(1 for item in statuses if item.get("ready"))
        return {
            "summary_version": manifest.get("summary_version") or SEMANTIC_SOURCE_SUMMARY_VERSION,
            "embedding_model_version": manifest.get("embedding_model_version"),
            "source_count": requested_total,
            "ready_source_count": ready_count,
            "pending_source_count": max(0, requested_total - ready_count),
            "embedded_count": int(manifest.get("embedded_count") or 0),
            "last_build_at": manifest.get("last_build_at"),
            "ingest_job": dict(active_job) if active_job else None,
            "sources": statuses,
        }

    def list_source_statuses(
        self,
        source_hashes: Optional[Sequence[str]] = None,
        *,
        sources: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        requested = {_normalize_id(value) for value in (source_hashes or []) if _normalize_id(value)}
        snapshot = self._get_summary_snapshot()
        records = snapshot.get("records") if isinstance(snapshot.get("records"), list) else []
        record_map = snapshot.get("record_map") if isinstance(snapshot.get("record_map"), dict) else {}
        resolved_sources = list(sources or [])
        if not resolved_sources:
            resolved_sources = self._resolve_sources(source_ids=requested if requested else None, scope_keys=None)
        if not resolved_sources and requested:
            resolved_sources = [{"pdf_hash": source_hash, "title": source_hash, "source_id": source_hash} for source_hash in sorted(requested)]
        statuses: List[Dict[str, Any]] = []
        for source in resolved_sources:
            source_hash = _normalize_id(source.get("pdf_hash") or source.get("source_hash"))
            if not source_hash:
                continue
            record = record_map.get(source_hash) or {}
            summary = record.get("summary") if isinstance(record.get("summary"), dict) else {}
            coverage = record.get("coverage") if isinstance(record.get("coverage"), dict) else {}
            statuses.append(
                {
                    "source_hash": source_hash,
                    "source_id": _normalize_id(source.get("source_id")) or _normalize_id(record.get("source_id")) or source_hash,
                    "source_title": _normalize_id(source.get("title")) or _normalize_id(record.get("source_title")) or source_hash,
                    "ready": bool(record.get("summary_text")),
                    "summary_updated_at": record.get("updated_at"),
                    "has_toc": bool((summary.get("toc") if isinstance(summary, dict) else []) or coverage.get("has_embedded_toc")),
                    "has_abstract": bool((summary.get("abstract") if isinstance(summary, dict) else None) or coverage.get("has_abstract")),
                    "has_conclusions": bool((summary.get("conclusions") if isinstance(summary, dict) else None) or coverage.get("has_conclusions")),
                    "figure_count": int(coverage.get("figure_count") or len(summary.get("figures") or [])),
                }
            )
        if not statuses and not requested:
            for record in records:
                source_hash = _normalize_id(record.get("source_hash"))
                summary = record.get("summary") if isinstance(record.get("summary"), dict) else {}
                coverage = record.get("coverage") if isinstance(record.get("coverage"), dict) else {}
                statuses.append(
                    {
                        "source_hash": source_hash,
                        "source_id": _normalize_id(record.get("source_id")) or source_hash,
                        "source_title": _normalize_id(record.get("source_title")) or source_hash,
                        "ready": bool(record.get("summary_text")),
                        "summary_updated_at": record.get("updated_at"),
                        "has_toc": bool((summary.get("toc") if isinstance(summary, dict) else []) or coverage.get("has_embedded_toc")),
                        "has_abstract": bool((summary.get("abstract") if isinstance(summary, dict) else None) or coverage.get("has_abstract")),
                        "has_conclusions": bool((summary.get("conclusions") if isinstance(summary, dict) else None) or coverage.get("has_conclusions")),
                        "figure_count": int(coverage.get("figure_count") or len(summary.get("figures") or [])),
                    }
                )
        statuses.sort(key=lambda item: str(item.get("source_title") or "").casefold())
        return statuses

    def search_summaries(
        self,
        query: str,
        *,
        source_hashes: Sequence[str],
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        return self.search_summaries_lexical(
            query,
            source_hashes=source_hashes,
            top_k=top_k,
        )

    def search_summaries_lexical(
        self,
        query: str,
        *,
        source_hashes: Sequence[str],
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        requested_hashes = [_normalize_id(value) for value in source_hashes if _normalize_id(value)]
        requested = set(requested_hashes)
        if not requested_hashes:
            return []

        snapshot = self._get_summary_snapshot()
        records = snapshot.get("records") if isinstance(snapshot.get("records"), list) else []
        record_positions = snapshot.get("record_positions") if isinstance(snapshot.get("record_positions"), dict) else {}
        documents = snapshot.get("documents") if isinstance(snapshot.get("documents"), list) else []
        version_key = str(snapshot.get("version_key") or "")

        candidate_positions = []
        seen_positions: Set[int] = set()
        for source_hash in requested_hashes:
            position = record_positions.get(source_hash)
            if not isinstance(position, int) or position in seen_positions:
                continue
            candidate_positions.append(position)
            seen_positions.add(position)
        if not candidate_positions:
            return []

        lexical_scores = semantic_lexical_service.score_texts(
            query,
            documents,
            cache_key=f"summary-records:{version_key}" if version_key else None,
        )
        lexical_max = max(
            [lexical_scores[position] for position in candidate_positions if lexical_scores[position] > 0.0],
            default=0.0,
        )
        hits: List[Dict[str, Any]] = []
        for position in candidate_positions:
            if position < 0 or position >= len(records):
                continue
            record = records[position]
            lexical_score = float(lexical_scores[position]) if position < len(lexical_scores) else 0.0
            if lexical_score <= 0.0:
                continue
            normalized_score = lexical_score / lexical_max if lexical_max > 0 else 0.0
            preview = self._build_preview(record)
            hits.append(
                {
                    "source_hash": _normalize_id(record.get("source_hash")),
                    "source_id": _normalize_id(record.get("source_id")),
                    "source_title": _normalize_id(record.get("source_title")),
                    "score": normalized_score,
                    "dense_score": 0.0,
                    "summary_preview": preview,
                    "coverage": dict(record.get("coverage") or {}),
                    "summary": dict(record.get("summary") or {}),
                }
            )
        hits.sort(key=lambda item: (-float(item.get("score") or 0.0), str(item.get("source_title") or "").casefold()))
        return hits[: max(1, min(int(top_k), len(hits)))]

    def search_summaries_dense(
        self,
        query_embedding: "np.ndarray",
        *,
        allowed_hashes: Optional[Set[str]] = None,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        from backend.repositories.semantic_source_summary_repository import load_source_summaries
        manifest, records, embeddings = load_source_summaries()
        if not records or embeddings.shape[0] == 0:
            return []
        scores = np.matmul(embeddings, query_embedding.astype(np.float32))
        hits: List[Dict[str, Any]] = []
        for index, record in enumerate(records):
            source_hash = _normalize_id(record.get("source_hash"))
            if not source_hash:
                continue
            if allowed_hashes is not None and source_hash not in allowed_hashes:
                continue
            if index >= scores.shape[0]:
                continue
            hits.append({
                "source_hash": source_hash,
                "source_id": _normalize_id(record.get("source_id")),
                "source_title": _normalize_id(record.get("source_title")),
                "score": float(scores[index]),
            })
        hits.sort(key=lambda item: -float(item.get("score") or 0.0))
        return hits[: max(1, min(int(top_k), len(hits)))]

    def find_missing_summary_hashes(
        self,
        *,
        sources: Sequence[Dict[str, Any]],
    ) -> List[str]:
        snapshot = self._get_summary_snapshot()
        record_map = snapshot.get("record_map") if isinstance(snapshot.get("record_map"), dict) else {}
        missing_hashes: List[str] = []
        for source in sources:
            source_hash = _normalize_id(source.get("pdf_hash") or source.get("source_hash"))
            if not source_hash:
                continue
            record = record_map.get(source_hash) or {}
            if str(record.get("summary_text") or "").strip():
                continue
            missing_hashes.append(source_hash)
        return missing_hashes

    def _get_summary_snapshot(self) -> Dict[str, Any]:
        manifest = load_summary_manifest()
        version_key = ":".join(
            [
                str(manifest.get("updated_at") or ""),
                str(manifest.get("source_count") or 0),
                str(manifest.get("ready_source_count") or 0),
            ]
        )
        with self._summary_cache_lock:
            cached = self._summary_snapshot
            if cached is not None and str(cached.get("version_key") or "") == version_key:
                return cached

            records = load_summary_records()
            record_map: Dict[str, Dict[str, Any]] = {}
            record_positions: Dict[str, int] = {}
            documents: List[str] = []
            for index, record in enumerate(records):
                source_hash = _normalize_id(record.get("source_hash"))
                if not source_hash:
                    documents.append("")
                    continue
                record_map[source_hash] = record
                record_positions[source_hash] = index
                documents.append(str(record.get("summary_text") or "").strip())

            snapshot = {
                "version_key": version_key,
                "manifest": manifest,
                "records": records,
                "record_map": record_map,
                "record_positions": record_positions,
                "documents": documents,
            }
            self._summary_snapshot = snapshot
            return snapshot

    def _ensure_worker_locked(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        worker = threading.Thread(
            target=self._run_worker,
            daemon=True,
            name="semantic-summary-queue",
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
                    current["phase"] = "parsing"
                    current["started_at"] = current.get("started_at") or _utc_now()
                    current["current_source_hash"] = source_hash
            started_at = time.perf_counter()
            try:
                source = self._resolve_single_source(source_hash)
                if source:
                    result = self._ingest_source(source)
                    self._log_ingest_success(result, duration_ms=int((time.perf_counter() - started_at) * 1000))
                    self._handle_success(source_hash, waiter_job_ids, result)
                else:
                    raise ValueError(f"source '{source_hash}' not found")
            except Exception as exc:
                logger.exception(
                    "[semantic_summary] Failed to process source_hash=%s duration_ms=%s error=%s",
                    source_hash,
                    int((time.perf_counter() - started_at) * 1000),
                    exc,
                )
                self._handle_failure(source_hash, waiter_job_ids, exc)

    def _ingest_source(self, source: Dict[str, Any]) -> Dict[str, Any]:
        from backend.repositories.semantic_source_summary_repository import load_source_summaries
        parsed = structured_source_parser_service.parse_source(source)
        summary_text = self._build_summary_text(parsed)
        manifest, records, existing_embeddings = load_source_summaries()
        record = {
            "source_hash": parsed.get("source_hash"),
            "source_id": parsed.get("source_id"),
            "source_title": parsed.get("source_title"),
            "summary_text": summary_text,
            "summary": parsed.get("summary"),
            "coverage": parsed.get("coverage"),
            "parser_version": parsed.get("parser_version"),
            "content_cached": bool(parsed.get("content_cached")),
            "updated_at": _utc_now(),
        }
        record_map = {
            _normalize_id(existing.get("source_hash")): (index, existing)
            for index, existing in enumerate(records)
            if _normalize_id(existing.get("source_hash"))
        }
        source_hash = _normalize_id(parsed.get("source_hash"))

        # Embed solo este summary
        new_vector = self._embedding_service.encode_text(summary_text, normalize=True)
        new_vector = np.asarray(new_vector, dtype=np.float32).reshape(1, -1)

        if source_hash in record_map:
            row_index, _existing = record_map[source_hash]
            records[row_index] = record
            # Reemplazar solo la fila correspondiente
            if existing_embeddings.shape[0] > row_index:
                existing_embeddings[row_index] = new_vector[0]
                embeddings = existing_embeddings
            else:
                embeddings = np.vstack([existing_embeddings, new_vector]).astype(np.float32)
        else:
            records.append(record)
            embeddings = np.vstack([existing_embeddings, new_vector]).astype(np.float32) if existing_embeddings.shape[0] > 0 else new_vector

        embedded_count = embeddings.shape[0]
        manifest["source_count"] = len(records)
        manifest["ready_source_count"] = sum(1 for item in records if str(item.get("summary_text") or "").strip())
        manifest["embedded_count"] = embedded_count
        manifest["summary_version"] = SEMANTIC_SOURCE_SUMMARY_VERSION
        manifest["embedding_model_version"] = SEMANTIC_SEARCH_EMBEDDING_MODEL
        manifest["last_build_at"] = record["updated_at"]
        manifest["updated_at"] = record["updated_at"]
        save_source_summaries(manifest, records, embeddings)
        return record

    def _log_ingest_success(self, record: Dict[str, Any], *, duration_ms: int) -> None:
        summary = record.get("summary") if isinstance(record.get("summary"), dict) else {}
        abstract = summary.get("abstract") if isinstance(summary.get("abstract"), dict) else {}
        conclusions = summary.get("conclusions") if isinstance(summary.get("conclusions"), dict) else {}
        figures = summary.get("figures") if isinstance(summary.get("figures"), list) else []
        toc = summary.get("toc") if isinstance(summary.get("toc"), list) else []
        summary_text = str(record.get("summary_text") or "")
        abstract_text = str(abstract.get("text") or "")
        conclusions_text = str(conclusions.get("text") or "")
        logger.info(
            "[semantic_summary] Processed source_hash=%s source_title=%s duration_ms=%s summary_chars=%s abstract_chars=%s conclusions_chars=%s figure_count=%s toc_count=%s content_cached=%s parser_version=%s",
            _normalize_id(record.get("source_hash")),
            _normalize_id(record.get("source_title")),
            duration_ms,
            len(summary_text),
            len(abstract_text),
            len(conclusions_text),
            len(figures),
            len(toc),
            bool(record.get("content_cached")),
            record.get("parser_version"),
        )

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

    def _resolve_sources(
        self,
        *,
        source_ids: Optional[Iterable[str]],
        scope_keys: Optional[Iterable[str]],
    ) -> List[Dict[str, Any]]:
        if scope_keys:
            return semantic_source_service.list_materialized_sources_for_scope(scope_keys, source_ids=source_ids)
        return semantic_source_service.list_materialized_sources(source_ids=source_ids)

    def _resolve_single_source(self, source_hash: str) -> Optional[Dict[str, Any]]:
        sources = semantic_source_service.list_materialized_sources([source_hash])
        for source in sources:
            if _normalize_id(source.get("pdf_hash")) == source_hash:
                return source
        return None

    def _build_summary_text(self, parsed: Dict[str, Any]) -> str:
        summary = parsed.get("summary") if isinstance(parsed.get("summary"), dict) else {}
        abstract = summary.get("abstract") if isinstance(summary.get("abstract"), dict) else {}
        conclusions = summary.get("conclusions") if isinstance(summary.get("conclusions"), dict) else {}
        figures = summary.get("figures") if isinstance(summary.get("figures"), list) else []
        toc = summary.get("toc") if isinstance(summary.get("toc"), list) else []
        parts: List[str] = [str(parsed.get("source_title") or "").strip()]
        if abstract:
            parts.append(f"Abstract\n{str(abstract.get('text') or '').strip()}")
        if conclusions:
            parts.append(f"Conclusions\n{str(conclusions.get('text') or '').strip()}")
        if figures:
            figure_lines = [
                f"{str(item.get('label') or '').strip()}: {str(item.get('caption') or '').strip()}".strip(": ")
                for item in figures
                if str(item.get("caption") or "").strip()
            ]
            if figure_lines:
                parts.append("Figures\n" + "\n".join(figure_lines))
        if toc:
            toc_lines = [
                f"{int(item.get('level') or 0)} {str(item.get('title') or '').strip()}".strip()
                for item in toc
                if str(item.get("title") or "").strip()
            ]
            if toc_lines:
                parts.append("Table of Contents\n" + "\n".join(toc_lines))
        return "\n\n".join(part for part in parts if str(part).strip()).strip()

    def _build_preview(self, record: Dict[str, Any]) -> str:
        summary = record.get("summary") if isinstance(record.get("summary"), dict) else {}
        abstract = summary.get("abstract") if isinstance(summary.get("abstract"), dict) else {}
        conclusions = summary.get("conclusions") if isinstance(summary.get("conclusions"), dict) else {}
        figures = summary.get("figures") if isinstance(summary.get("figures"), list) else []
        if str(abstract.get("text") or "").strip():
            return str(abstract.get("text") or "").strip()[:400]
        if str(conclusions.get("text") or "").strip():
            return str(conclusions.get("text") or "").strip()[:400]
        if figures:
            return str((figures[0] or {}).get("caption") or "").strip()[:400]
        return str(record.get("summary_text") or "").strip()[:400]


semantic_source_summary_service = SemanticSourceSummaryService()
