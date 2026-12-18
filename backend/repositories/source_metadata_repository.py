from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.repositories.workspace_state import load_source_metadata_store, update_source_metadata_store, utc_iso_timestamp


def _utc_now() -> str:
    return utc_iso_timestamp(datetime.now(timezone.utc))


def _normalize_pdf_hash(pdf_hash: Any) -> str:
    return str(pdf_hash or "").strip()


def list_source_metadata_records() -> List[Dict[str, Any]]:
    store = load_source_metadata_store()
    records = store.get("records") if isinstance(store, dict) else {}
    if not isinstance(records, dict):
        return []
    return [dict(value) for value in records.values() if isinstance(value, dict)]


def get_source_metadata_record(pdf_hash: str) -> Optional[Dict[str, Any]]:
    normalized_hash = _normalize_pdf_hash(pdf_hash)
    if not normalized_hash:
        return None

    store = load_source_metadata_store()
    records = store.get("records") if isinstance(store, dict) else {}
    if not isinstance(records, dict):
        return None

    value = records.get(normalized_hash)
    return dict(value) if isinstance(value, dict) else None


def get_source_metadata_job(pdf_hash: str) -> Optional[Dict[str, Any]]:
    normalized_hash = _normalize_pdf_hash(pdf_hash)
    if not normalized_hash:
        return None

    store = load_source_metadata_store()
    jobs = store.get("jobs") if isinstance(store, dict) else {}
    if not isinstance(jobs, dict):
        return None

    value = jobs.get(normalized_hash)
    return dict(value) if isinstance(value, dict) else None


def upsert_source_metadata_record(record: Dict[str, Any]) -> Dict[str, Any]:
    normalized_hash = _normalize_pdf_hash(record.get("pdf_hash"))
    if not normalized_hash:
        raise ValueError("pdf_hash is required to upsert source metadata.")

    result: Dict[str, Any] = {}

    def mutator(store: Dict[str, Dict[str, Any]]) -> None:
        nonlocal result
        records = store.setdefault("records", {})
        existing = records.get(normalized_hash) if isinstance(records.get(normalized_hash), dict) else {}
        now = _utc_now()
        merged = {
            **existing,
            **record,
            "metadata_id": record.get("metadata_id") or existing.get("metadata_id") or f"meta-{normalized_hash[:12]}",
            "source_id": record.get("source_id") or existing.get("source_id") or normalized_hash,
            "pdf_hash": normalized_hash,
            "created_at": existing.get("created_at") or record.get("created_at") or now,
            "updated_at": record.get("updated_at") or now,
        }
        records[normalized_hash] = merged
        result = dict(merged)

    update_source_metadata_store(mutator)
    return result


def upsert_source_metadata_job(job: Dict[str, Any]) -> Dict[str, Any]:
    normalized_hash = _normalize_pdf_hash(job.get("pdf_hash"))
    if not normalized_hash:
        raise ValueError("pdf_hash is required to upsert source metadata job.")

    result: Dict[str, Any] = {}

    def mutator(store: Dict[str, Dict[str, Any]]) -> None:
        nonlocal result
        jobs = store.setdefault("jobs", {})
        existing = jobs.get(normalized_hash) if isinstance(jobs.get(normalized_hash), dict) else {}
        merged = {
            **existing,
            **job,
            "job_id": job.get("job_id") or existing.get("job_id") or f"job-{normalized_hash[:12]}",
            "pdf_hash": normalized_hash,
        }
        jobs[normalized_hash] = merged
        result = dict(merged)

    update_source_metadata_store(mutator)
    return result
