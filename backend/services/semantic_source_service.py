from __future__ import annotations

import os
import threading
import time
from typing import Any, Dict, Iterable, List, Optional, Set

from backend.services.search_scope_service import search_scope_service
from backend.services.highlight_store import load_sources_index
from backend.services.pdf_content import find_pdf_path_by_hash
from backend.services.source_metadata_service import source_metadata_service


def _normalize_id(value: Any) -> str:
    return str(value or "").strip()


class SemanticSourceService:
    def __init__(self) -> None:
        self._cache_lock = threading.Lock()
        self._materialized_sources_cache: Optional[Dict[str, Any]] = None

    def list_materialized_sources(
        self,
        source_ids: Optional[Iterable[str]] = None,
    ) -> List[Dict[str, Any]]:
        requested_ids: Set[str] = {
            _normalize_id(value)
            for value in (source_ids or [])
            if _normalize_id(value)
        }
        cached_sources = self._get_cached_materialized_sources()
        if cached_sources is not None:
            if not requested_ids:
                return [dict(source) for source in cached_sources]
            return [
                dict(source)
                for source in cached_sources
                if _normalize_id(source.get("pdf_hash")) in requested_ids
                or _normalize_id(source.get("source_id")) in requested_ids
            ]
        metadata_by_hash = {
            _normalize_id(record.get("pdf_hash")): record
            for record in source_metadata_service.list_metadata_records()
            if _normalize_id(record.get("pdf_hash"))
        }

        sources: List[Dict[str, Any]] = []
        seen_hashes: Set[str] = set()
        for source in load_sources_index():
            pdf_hash = _normalize_id(source.get("pdf_hash"))
            if not pdf_hash or pdf_hash in seen_hashes:
                continue
            pdf_path = find_pdf_path_by_hash(pdf_hash)
            if not pdf_path:
                continue

            seen_hashes.add(pdf_hash)
            metadata = metadata_by_hash.get(pdf_hash) or {}
            source_id = self._build_source_id(
                pdf_hash=pdf_hash,
                pdf_path=pdf_path,
                metadata=metadata,
            )
            if requested_ids and pdf_hash not in requested_ids and source_id not in requested_ids:
                continue

            source_label = _normalize_id(source.get("source")) or os.path.basename(pdf_path)
            title = _normalize_id(metadata.get("title")) or source_label
            sources.append(
                {
                    "source_id": source_id,
                    "source_hash": pdf_hash,
                    "pdf_hash": pdf_hash,
                    "title": title,
                    "source_label": source_label,
                    "language": _normalize_id(metadata.get("language")) or None,
                    "pdf_path": pdf_path,
                }
            )

        sources.sort(key=lambda item: (str(item.get("title") or "").casefold(), item.get("source_id") or ""))
        if not requested_ids:
            self._set_cached_materialized_sources(sources)
        return sources

    def list_materialized_sources_for_scope(
        self,
        scope_keys: Iterable[str],
        *,
        source_ids: Optional[Iterable[str]] = None,
    ) -> List[Dict[str, Any]]:
        normalized_scope_keys = [
            _normalize_id(value)
            for value in scope_keys
            if _normalize_id(value)
        ]
        if not normalized_scope_keys:
            return self.list_materialized_sources(source_ids=source_ids)

        scope_filters = search_scope_service.resolve_scope_filters(normalized_scope_keys)
        allowed_pdf_hashes = {
            _normalize_id(value)
            for value in (scope_filters.get("pdf_hashes") or set())
            if _normalize_id(value)
        }
        if not allowed_pdf_hashes:
            return []

        scoped_sources = [
            source
            for source in self.list_materialized_sources(source_ids=source_ids)
            if _normalize_id(source.get("pdf_hash")) in allowed_pdf_hashes
            or _normalize_id(source.get("source_hash")) in allowed_pdf_hashes
        ]
        return scoped_sources

    def _build_source_id(
        self,
        *,
        pdf_hash: str,
        pdf_path: str,
        metadata: Dict[str, Any],
    ) -> str:
        metadata_source_id = _normalize_id(metadata.get("source_id"))
        if metadata_source_id and metadata_source_id != pdf_hash:
            return metadata_source_id
        return os.path.basename(pdf_path)

    def _get_cached_materialized_sources(self) -> Optional[List[Dict[str, Any]]]:
        with self._cache_lock:
            cached = self._materialized_sources_cache
            if cached is None:
                return None
            if float(cached.get("expires_at") or 0.0) <= time.monotonic():
                self._materialized_sources_cache = None
                return None
            sources = cached.get("sources")
            if not isinstance(sources, list):
                self._materialized_sources_cache = None
                return None
            return sources

    def _set_cached_materialized_sources(self, sources: List[Dict[str, Any]]) -> None:
        with self._cache_lock:
            self._materialized_sources_cache = {
                "expires_at": time.monotonic() + 15.0,
                "sources": [dict(source) for source in sources],
            }


semantic_source_service = SemanticSourceService()
