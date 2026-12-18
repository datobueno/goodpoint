from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.core.errors import http_error
from backend.repositories.source_metadata_repository import (
    get_source_metadata_job,
    get_source_metadata_record,
    list_source_metadata_records,
    upsert_source_metadata_job,
    upsert_source_metadata_record,
)
from backend.repositories.workspace_state import utc_iso_timestamp
from backend.services.csl_builder import build_csl_json
from backend.services.pdf_content import find_pdf_path_by_hash
from backend.services.zotero_metadata_mapping import build_zotero_metadata_candidate, merge_zotero_metadata


VALID_METADATA_STATUSES = {"pending", "processing", "complete", "partial", "failed"}


def _utc_now() -> str:
    return utc_iso_timestamp(datetime.now(timezone.utc))


def _string(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    return text or None


def _safe_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_pdf_hash(pdf_hash: Any) -> str:
    return str(pdf_hash or "").strip()


class SourceMetadataService:
    def get_metadata(self, pdf_hash: str) -> Optional[Dict[str, Any]]:
        return get_source_metadata_record(pdf_hash)

    def get_job(self, pdf_hash: str) -> Optional[Dict[str, Any]]:
        return get_source_metadata_job(pdf_hash)

    def list_metadata_records(self) -> List[Dict[str, Any]]:
        return list_source_metadata_records()

    def start_job(self, pdf_hash: str, *, source: Optional[str] = None) -> Dict[str, Any]:
        normalized_hash = _normalize_pdf_hash(pdf_hash)
        if not normalized_hash:
            raise ValueError("pdf_hash is required to start a metadata job.")
        existing = self.get_job(normalized_hash) or {}
        payload = {
            "pdf_hash": normalized_hash,
            "source": _string(source) or existing.get("source"),
            "status": "processing",
            "started_at": _utc_now(),
            "completed_at": None,
            "error": None,
            "resolver_attempts": [],
            "selected_strategy": None,
        }
        return upsert_source_metadata_job(payload)

    def upsert_metadata(self, record: Dict[str, Any]) -> Dict[str, Any]:
        payload = dict(record or {})
        payload["pdf_hash"] = _normalize_pdf_hash(payload.get("pdf_hash"))
        if not payload["pdf_hash"]:
            raise ValueError("pdf_hash is required to upsert metadata.")
        payload["source"] = _string(payload.get("source"))
        payload["title"] = _string(payload.get("title"))
        payload["creators"] = payload.get("creators") if isinstance(payload.get("creators"), list) else []
        payload["year"] = _safe_int(payload.get("year"))
        payload["publication_title"] = _string(payload.get("publication_title"))
        payload["publisher"] = _string(payload.get("publisher"))
        payload["volume"] = _string(payload.get("volume"))
        payload["issue"] = _string(payload.get("issue"))
        payload["pages"] = _string(payload.get("pages"))
        payload["doi"] = _string(payload.get("doi"))
        payload["isbn"] = _string(payload.get("isbn"))
        payload["pmid"] = _string(payload.get("pmid"))
        payload["url"] = _string(payload.get("url"))
        payload["item_type"] = _string(payload.get("item_type"))
        payload["language"] = _string(payload.get("language"))
        payload["abstract"] = _string(payload.get("abstract"))
        payload["source_id"] = _string(payload.get("source_id")) or payload["pdf_hash"]
        payload["extraction_source"] = _string(payload.get("extraction_source"))
        payload["zotero_item_key"] = _string(payload.get("zotero_item_key"))
        payload["zotero_attachment_key"] = _string(payload.get("zotero_attachment_key"))
        payload["csl_json"] = build_csl_json(payload)
        return upsert_source_metadata_record(payload)

    def complete_job(
        self,
        pdf_hash: str,
        *,
        status: str,
        source: Optional[str] = None,
        resolver_attempts: Optional[List[Dict[str, Any]]] = None,
        selected_strategy: Optional[str] = None,
        error: Optional[str] = None,
    ) -> Dict[str, Any]:
        normalized_hash = _normalize_pdf_hash(pdf_hash)
        if not normalized_hash:
            raise ValueError("pdf_hash is required to complete a metadata job.")
        if status not in VALID_METADATA_STATUSES:
            raise ValueError(f"Unsupported metadata status: {status}")

        existing = self.get_job(normalized_hash) or {}
        payload = {
            "pdf_hash": normalized_hash,
            "source": _string(source) or existing.get("source"),
            "status": status,
            "started_at": existing.get("started_at") or _utc_now(),
            "completed_at": _utc_now(),
            "error": _string(error),
            "resolver_attempts": resolver_attempts if isinstance(resolver_attempts, list) else (existing.get("resolver_attempts") or []),
            "selected_strategy": _string(selected_strategy) or existing.get("selected_strategy"),
        }
        return upsert_source_metadata_job(payload)

    def persist_extraction_result(
        self,
        *,
        pdf_hash: str,
        source: Optional[str],
        extraction_result: Dict[str, Any],
        zotero_item_key: Optional[str] = None,
        zotero_attachment_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        metadata = dict(extraction_result.get("metadata") or {})
        metadata["pdf_hash"] = _normalize_pdf_hash(pdf_hash)
        metadata["source"] = _string(source)
        if zotero_item_key:
            metadata["zotero_item_key"] = _string(zotero_item_key)
        if zotero_attachment_key:
            metadata["zotero_attachment_key"] = _string(zotero_attachment_key)
        record = self.upsert_metadata(metadata)
        self.complete_job(
            pdf_hash,
            status=str(extraction_result.get("status") or "partial"),
            source=source,
            resolver_attempts=extraction_result.get("resolver_attempts"),
            selected_strategy=extraction_result.get("selected_strategy"),
            error=extraction_result.get("error"),
        )
        return record

    def apply_zotero_item(self, *, pdf_hash: str, zotero_item: Dict[str, Any]) -> Dict[str, Any]:
        normalized_hash = _normalize_pdf_hash(pdf_hash)
        if not normalized_hash:
            raise ValueError("pdf_hash is required to apply Zotero metadata.")

        current = self.get_metadata(normalized_hash) or {"pdf_hash": normalized_hash}
        candidate = build_zotero_metadata_candidate(zotero_item)
        merged = merge_zotero_metadata(current, candidate)
        merged["pdf_hash"] = normalized_hash
        merged["source"] = _string(current.get("source")) or _string(zotero_item.get("title"))
        record = self.upsert_metadata(merged)
        current_job = self.get_job(normalized_hash) or {}
        resolver_attempts = list(current_job.get("resolver_attempts") or [])
        resolver_attempts.append(
            {
                "provider": "zotero",
                "strategy": "snapshot_merge",
                "identifier": _string(zotero_item.get("item_key")),
                "status": "success",
            }
        )
        self.complete_job(
            normalized_hash,
            status=self._derive_status_from_metadata(record),
            source=record.get("source"),
            resolver_attempts=resolver_attempts,
            selected_strategy="zotero_merge",
            error=None,
        )
        return record

    def get_source_metadata_response(self, source_hash: str) -> Dict[str, Any]:
        normalized_hash = _normalize_pdf_hash(source_hash)
        if not normalized_hash:
            raise http_error(400, "INVALID_SOURCE_HASH", "source_hash is required.")

        record = self.get_metadata(normalized_hash)
        job = self.get_job(normalized_hash)
        if not record and not job:
            if not find_pdf_path_by_hash(normalized_hash):
                raise http_error(404, "SOURCE_METADATA_NOT_FOUND", f"No metadata found for source: {normalized_hash}")
            return {
                "source_hash": normalized_hash,
                "source": (job or {}).get("source"),
                "status": "pending",
                "metadata": None,
                "job": None,
            }

        status = str((job or {}).get("status") or self._derive_status_from_metadata(record or {}))
        return {
            "source_hash": normalized_hash,
            "source": (record or {}).get("source") or (job or {}).get("source"),
            "status": status,
            "metadata": record,
            "job": job,
        }

    def get_summary_map(self) -> Dict[str, Dict[str, Any]]:
        summary: Dict[str, Dict[str, Any]] = {}
        for record in self.list_metadata_records():
            pdf_hash = _normalize_pdf_hash(record.get("pdf_hash"))
            if not pdf_hash:
                continue
            job = self.get_job(pdf_hash)
            summary[pdf_hash] = {
                "title": record.get("title"),
                "year": record.get("year"),
                "metadata_status": (job or {}).get("status") or self._derive_status_from_metadata(record),
                "source": record.get("source"),
            }
        return summary

    def _derive_status_from_metadata(self, record: Dict[str, Any]) -> str:
        if not record:
            return "pending"
        title = bool(record.get("title"))
        creators = bool(record.get("creators"))
        year = bool(record.get("year"))
        if title and creators and year:
            return "complete"
        if any(
            record.get(field)
            for field in ["title", "creators", "year", "doi", "isbn", "pmid", "publication_title", "publisher", "url"]
        ):
            return "partial"
        return "failed"


source_metadata_service = SourceMetadataService()
