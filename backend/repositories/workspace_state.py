import json
import os
import tempfile
import threading
from datetime import datetime
from typing import Any, Callable, Dict, Optional

from backend.core.paths import GENERATED_DIR
GENERATED_JSON_PATH = str(GENERATED_DIR / "highlights.json")
SPACES_PATH = str(GENERATED_DIR / "spaces.json")
ASSIGNMENTS_PATH = str(GENERATED_DIR / "space_assignments.json")
CLUSTERS_PATH = str(GENERATED_DIR / "highlight_clusters.json")
CLUSTER_ASSIGNMENTS_PATH = str(GENERATED_DIR / "cluster_assignments.json")
SOURCE_METADATA_PATH = str(GENERATED_DIR / "source_metadata.json")
ZOTERO_CONNECTION_PATH = str(GENERATED_DIR / "zotero_connection.json")
ZOTERO_SNAPSHOT_PATH = str(GENERATED_DIR / "zotero_snapshot.json")
ZOTERO_PROCESSING_STATES = {"annotations_loading", "materializing"}
ZOTERO_READY_STATES = {"annotations_loaded", "materialized"}
ZOTERO_MATERIALIZED_STATES = {"materialized"}
ZOTERO_FAILURE_STATES = {"annotations_failed", "materialization_failed"}

_zotero_snapshot_lock = threading.Lock()
_source_metadata_lock = threading.Lock()


def load_json(path: str, default: Any):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(default, f)
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def save_json_atomic(path: str, data: Any, ensure_ascii: bool = False, indent: Optional[int] = None) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=ensure_ascii, indent=indent)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def load_spaces():
    return load_json(SPACES_PATH, [])


def save_spaces(spaces) -> None:
    save_json(SPACES_PATH, spaces)


def load_space_assignments():
    return load_json(ASSIGNMENTS_PATH, [])


def save_space_assignments(assignments) -> None:
    save_json(ASSIGNMENTS_PATH, assignments)


def load_highlight_clusters():
    return load_json(CLUSTERS_PATH, [])


def save_highlight_clusters(clusters) -> None:
    save_json(CLUSTERS_PATH, clusters)


def load_cluster_assignments():
    return load_json(CLUSTER_ASSIGNMENTS_PATH, [])


def save_cluster_assignments(assignments) -> None:
    save_json(CLUSTER_ASSIGNMENTS_PATH, assignments)


def load_zotero_connection():
    return load_json(
        ZOTERO_CONNECTION_PATH,
        {
            "provider": "zotero",
            "status": "disconnected",
            "library_id": None,
            "username": None,
            "permission_scope": "read",
            "last_synced_at": None,
            "last_error": None,
        },
    )


def save_zotero_connection(connection) -> None:
    save_json_atomic(ZOTERO_CONNECTION_PATH, connection, ensure_ascii=False, indent=2)


def load_zotero_snapshot():
    return load_json(
        ZOTERO_SNAPSHOT_PATH,
        {
            "provider": "zotero",
            "library_id": None,
            "library_version": 0,
            "synced_at": None,
            "collections": [],
            "items": [],
        },
    )


def save_zotero_snapshot(snapshot) -> None:
    save_json_atomic(ZOTERO_SNAPSHOT_PATH, snapshot, ensure_ascii=False, indent=2)


def update_zotero_snapshot(mutator: Callable[[Dict[str, Any]], None]) -> Dict[str, Any]:
    with _zotero_snapshot_lock:
        snapshot = load_zotero_snapshot()
        mutator(snapshot)
        save_zotero_snapshot(snapshot)
        return snapshot


def load_source_metadata_store() -> Dict[str, Dict[str, Any]]:
    store = load_json(
        SOURCE_METADATA_PATH,
        {
            "records": {},
            "jobs": {},
        },
    )
    if not isinstance(store, dict):
        return {"records": {}, "jobs": {}}

    records = store.get("records")
    jobs = store.get("jobs")
    return {
        "records": records if isinstance(records, dict) else {},
        "jobs": jobs if isinstance(jobs, dict) else {},
    }


def save_source_metadata_store(store: Dict[str, Dict[str, Any]]) -> None:
    payload = {
        "records": store.get("records") if isinstance(store.get("records"), dict) else {},
        "jobs": store.get("jobs") if isinstance(store.get("jobs"), dict) else {},
    }
    save_json_atomic(SOURCE_METADATA_PATH, payload, ensure_ascii=False, indent=2)


def update_source_metadata_store(mutator: Callable[[Dict[str, Dict[str, Any]]], None]) -> Dict[str, Dict[str, Any]]:
    with _source_metadata_lock:
        store = load_source_metadata_store()
        mutator(store)
        save_source_metadata_store(store)
        return store


def normalize_zotero_processing_status(
    status: Any,
    *,
    pdf_hash: Optional[str] = None,
    highlight_count: int = 0,
    has_pdf_attachment: bool = True,
) -> str:
    if not has_pdf_attachment:
        return "missing_attachment"

    normalized = str(status or "").strip()
    normalized_pdf_hash = str(pdf_hash or "").strip()

    if normalized in {"materializing", "materialized"}:
        return "materialized" if normalized_pdf_hash else "indexed"
    if normalized in {"annotations_loading", "annotations_loaded"}:
        return "materialized" if normalized_pdf_hash else "annotations_loaded"
    if normalized in {"pending_processing", "processing", "processed"}:
        if normalized_pdf_hash:
            return "materialized"
        if highlight_count > 0:
            return "annotations_loaded"
        return "indexed"
    if normalized in ZOTERO_FAILURE_STATES:
        return normalized
    if normalized == "missing_attachment":
        return "missing_attachment"
    if normalized_pdf_hash:
        return "materialized"
    if highlight_count > 0:
        return "annotations_loaded"
    return "indexed"


def get_zotero_processing_summary(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []
    queue_count = 0
    processed_count = 0
    failed_count = 0
    highlights_extracted = 0

    for item in items:
        highlight_count = 0
        try:
            highlight_count = max(0, int(item.get("highlight_count") or 0))
        except (TypeError, ValueError):
            highlight_count = 0

        status = normalize_zotero_processing_status(
            item.get("processing_status"),
            pdf_hash=item.get("pdf_hash"),
            highlight_count=highlight_count,
            has_pdf_attachment=bool(item.get("has_pdf_attachment")),
        )
        if status in ZOTERO_PROCESSING_STATES:
            queue_count += 1
        elif status in ZOTERO_MATERIALIZED_STATES:
            processed_count += 1
        elif status in ZOTERO_FAILURE_STATES:
            failed_count += 1

        highlights_extracted += highlight_count

    return {
        "pdfs_queued": queue_count,
        "pdfs_processed": processed_count,
        "pdfs_failed": failed_count,
        "highlights_extracted": highlights_extracted,
        "processing_in_progress": queue_count > 0,
    }


def utc_iso_timestamp(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat().replace("+00:00", "Z")
