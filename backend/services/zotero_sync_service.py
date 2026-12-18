import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from backend.repositories.workspace_state import (
    get_zotero_processing_summary,
    load_zotero_snapshot,
    normalize_zotero_processing_status,
    save_zotero_snapshot,
    utc_iso_timestamp,
)
from backend.services.zotero_api import ZoteroApiClient, ZoteroApiError
from backend.services.zotero_connection_service import (
    ensure_active_zotero_credentials,
    zotero_connection_service,
)
from backend.services.zotero_pdf_ingestion_service import zotero_pdf_ingestion_service


EXCLUDED_ITEM_TYPES = {"annotation", "attachment", "note"}
COMPATIBLE_ATTACHMENT_LINK_MODES = {"imported_file", "imported_url"}
ATTACHMENT_PRIORITY = {
    "imported_file": 0,
    "imported_url": 1,
}
ZOTERO_BATCH_SIZE = 50


def _extract_data(entry: Dict[str, Any]) -> Dict[str, Any]:
    data = entry.get("data")
    return data if isinstance(data, dict) else entry


def _normalize_creator(creator: Dict[str, Any]) -> Optional[str]:
    name = str(creator.get("name") or "").strip()
    if name:
        return name

    first_name = str(creator.get("firstName") or "").strip()
    last_name = str(creator.get("lastName") or "").strip()
    full_name = " ".join(part for part in [first_name, last_name] if part)
    return full_name or None


def _extract_year(value: Any) -> Optional[str]:
    match = re.search(r"\b(\d{4})\b", str(value or ""))
    return match.group(1) if match else None


def _optional_string(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    return text or None


class ZoteroSyncService:
    def sync_library(self) -> Dict[str, Any]:
        credentials = ensure_active_zotero_credentials()
        if not credentials:
            snapshot = load_zotero_snapshot()
            has_snapshot = bool(snapshot.get("collections") or snapshot.get("items"))
            zotero_connection_service.update_status(
                status="degraded" if has_snapshot else "disconnected",
                last_error="Reconnect Zotero with your read-only API key to refresh the library.",
            )
            raise ZoteroApiError(
                409,
                "ZOTERO_RECONNECT_REQUIRED",
                "Reconnect Zotero with your read-only API key to refresh the library.",
            )

        if zotero_pdf_ingestion_service.is_processing():
            snapshot = load_zotero_snapshot()
            zotero_connection_service.update_status(
                status="processing",
                last_error=None,
                last_synced_at=snapshot.get("synced_at"),
                library_id=credentials.user_id,
            )
            return self._build_sync_response(snapshot, status="processing")

        zotero_connection_service.update_status(status="syncing", last_error=None)

        client = ZoteroApiClient(api_key=credentials.api_key, user_id=credentials.user_id)
        previous_snapshot = load_zotero_snapshot()

        try:
            collections_raw = client.fetch_all_collections()
            items_raw = client.fetch_all_top_level_items()
            synced_at = utc_iso_timestamp(datetime.now(timezone.utc))
            snapshot = self._build_snapshot(
                client=client,
                library_id=credentials.user_id,
                synced_at=synced_at,
                collections_raw=collections_raw,
                items_raw=items_raw,
                previous_snapshot=previous_snapshot,
            )
            save_zotero_snapshot(snapshot)

            summary = get_zotero_processing_summary(snapshot)
            status = "processing" if summary["processing_in_progress"] else "connected"
            zotero_connection_service.update_status(
                status=status,
                last_error=None,
                last_synced_at=synced_at,
                library_id=credentials.user_id,
            )
            return self._build_sync_response(snapshot, status=status)
        except ZoteroApiError as exc:
            snapshot = load_zotero_snapshot()
            has_snapshot = bool(snapshot.get("collections") or snapshot.get("items"))
            zotero_connection_service.update_status(
                status="degraded" if has_snapshot else "error",
                last_error=exc.message,
            )
            raise

    def _build_snapshot(
        self,
        *,
        client: ZoteroApiClient,
        library_id: str,
        synced_at: str,
        collections_raw: List[Dict[str, Any]],
        items_raw: List[Dict[str, Any]],
        previous_snapshot: Dict[str, Any],
    ) -> Dict[str, Any]:
        collections = [self._normalize_collection(item) for item in collections_raw]
        previous_items = {
            str(item.get("item_key") or "").strip(): item
            for item in (previous_snapshot.get("items") or [])
            if str(item.get("item_key") or "").strip()
        }
        items = [
            normalized
            for normalized in (
                self._normalize_item(client, item, previous_items.get(str(_extract_data(item).get("key") or "").strip()))
                for item in items_raw
            )
            if normalized is not None
        ]
        library_version = max(
            [self._coerce_version(collection.get("version")) for collection in collections]
            + [self._coerce_version(item.get("version")) for item in items]
            + [self._coerce_version(previous_snapshot.get("library_version"))]
        )
        return {
            "provider": "zotero",
            "library_id": library_id,
            "library_version": library_version,
            "synced_at": synced_at,
            "collections": collections,
            "items": items,
        }

    def refresh_collections(self) -> Dict[str, Any]:
        credentials = ensure_active_zotero_credentials()
        if not credentials:
            snapshot = load_zotero_snapshot()
            has_snapshot = bool(snapshot.get("collections") or snapshot.get("items"))
            zotero_connection_service.update_status(
                status="degraded" if has_snapshot else "disconnected",
                last_error="Reconnect Zotero with your read-only API key to refresh the library.",
            )
            raise ZoteroApiError(
                409,
                "ZOTERO_RECONNECT_REQUIRED",
                "Reconnect Zotero with your read-only API key to refresh the library.",
            )

        client = ZoteroApiClient(api_key=credentials.api_key, user_id=credentials.user_id)
        snapshot = load_zotero_snapshot()
        current_library_version = self._coerce_version(snapshot.get("library_version")) or self._infer_snapshot_library_version(
            snapshot
        )
        collection_versions, latest_library_version, not_modified = client.fetch_collection_versions(
            since=current_library_version,
            if_modified_since_version=current_library_version if current_library_version > 0 else None,
        )
        item_versions, latest_item_library_version, items_not_modified = client.fetch_top_level_item_versions(
            since=current_library_version,
            if_modified_since_version=current_library_version if current_library_version > 0 else None,
        )
        if not_modified and items_not_modified:
            return snapshot

        collections = snapshot.get("collections") if isinstance(snapshot.get("collections"), list) else []
        existing_by_key = {
            str(collection.get("collection_key") or "").strip(): dict(collection)
            for collection in collections
            if str(collection.get("collection_key") or "").strip()
        }
        existing_versions = {
            key: self._coerce_version(collection.get("version"))
            for key, collection in existing_by_key.items()
        }

        changed_keys = [
            key
            for key, remote_version in collection_versions.items()
            if existing_versions.get(key) != remote_version
        ]

        items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []
        existing_items_by_key = {
            str(item.get("item_key") or "").strip(): dict(item)
            for item in items
            if str(item.get("item_key") or "").strip()
        }
        existing_item_versions = {
            key: self._coerce_version(item.get("version"))
            for key, item in existing_items_by_key.items()
        }
        changed_item_keys = [
            key
            for key, remote_version in item_versions.items()
            if existing_item_versions.get(key) != remote_version
        ]

        deleted_payload: Dict[str, Any] = {}
        deleted_version: Optional[int] = None
        if current_library_version > 0:
            deleted_payload, deleted_version = client.fetch_deleted(since=current_library_version)
        deleted_collection_keys = {
            str(key or "").strip()
            for key in (deleted_payload.get("collections") or [])
            if str(key or "").strip()
        }

        for collection_key in deleted_collection_keys:
            existing_by_key.pop(collection_key, None)

        deleted_item_keys = {
            str(key or "").strip()
            for key in (deleted_payload.get("items") or [])
            if str(key or "").strip()
        }
        for item_key in deleted_item_keys:
            existing_items_by_key.pop(item_key, None)

        if changed_keys:
            for batch in self._chunked(changed_keys, ZOTERO_BATCH_SIZE):
                for raw_collection in client.fetch_collections_by_keys(list(batch)):
                    normalized = self._normalize_collection(raw_collection)
                    collection_key = str(normalized.get("collection_key") or "").strip()
                    if not collection_key:
                        continue
                    existing_by_key[collection_key] = normalized

        if changed_item_keys:
            for batch in self._chunked(changed_item_keys, ZOTERO_BATCH_SIZE):
                for raw_item in client.fetch_items_by_keys(list(batch)):
                    raw_item_key = str(_extract_data(raw_item).get("key") or "").strip()
                    normalized = self._normalize_item(client, raw_item, existing_items_by_key.get(raw_item_key))
                    if normalized is None:
                        existing_items_by_key.pop(raw_item_key, None)
                        continue
                    existing_items_by_key[raw_item_key] = normalized

        direct_item_counts_by_collection: Dict[str, int] = {}
        for item in existing_items_by_key.values():
            for collection_key in (item.get("collection_keys") or []):
                normalized_collection_key = str(collection_key or "").strip()
                if not normalized_collection_key:
                    continue
                direct_item_counts_by_collection[normalized_collection_key] = (
                    direct_item_counts_by_collection.get(normalized_collection_key, 0) + 1
                )

        collections_requiring_item_backfill = set(changed_keys)
        for collection_key, collection in existing_by_key.items():
            if direct_item_counts_by_collection.get(collection_key, 0) > 0:
                continue
            if self._coerce_version(collection.get("version")) >= current_library_version:
                collections_requiring_item_backfill.add(collection_key)

        for collection_key in sorted(collections_requiring_item_backfill):
            for raw_item in client.fetch_collection_top_items(collection_key):
                raw_item_key = str(_extract_data(raw_item).get("key") or "").strip()
                normalized = self._normalize_item(client, raw_item, existing_items_by_key.get(raw_item_key))
                if normalized is None:
                    existing_items_by_key.pop(raw_item_key, None)
                    continue
                existing_items_by_key[raw_item_key] = normalized

        snapshot["provider"] = "zotero"
        snapshot["library_id"] = snapshot.get("library_id") or credentials.user_id
        snapshot["library_version"] = (
            deleted_version
            or latest_item_library_version
            or latest_library_version
            or current_library_version
        )
        snapshot["synced_at"] = utc_iso_timestamp(datetime.now(timezone.utc))
        snapshot["collections"] = sorted(
            existing_by_key.values(),
            key=lambda collection: (
                str(collection.get("parent_collection_key") or "").strip().lower(),
                str(collection.get("name") or "").strip().lower(),
                str(collection.get("collection_key") or "").strip().lower(),
            ),
        )
        snapshot["items"] = sorted(
            existing_items_by_key.values(),
            key=lambda item: (
                str(item.get("title") or "").strip().lower(),
                str(item.get("item_key") or "").strip().lower(),
            ),
        )
        save_zotero_snapshot(snapshot)
        return snapshot

    def _normalize_collection(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        data = _extract_data(entry)
        collection_key = str(entry.get("key") or data.get("key") or "").strip()
        name = str(data.get("name") or "").strip() or "Untitled collection"
        parent_collection_key = str(data.get("parentCollection") or "").strip() or None
        version = self._coerce_version(entry.get("version") or data.get("version"))

        return {
            "collection_key": collection_key,
            "name": name,
            "parent_collection_key": parent_collection_key,
            "version": version,
        }

    def _normalize_item(
        self,
        client: ZoteroApiClient,
        entry: Dict[str, Any],
        previous_item: Optional[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        data = _extract_data(entry)
        item_type = str(data.get("itemType") or "").strip()
        if item_type in EXCLUDED_ITEM_TYPES:
            return None

        item_key = str(entry.get("key") or data.get("key") or "").strip()
        title = str(data.get("title") or data.get("shortTitle") or "").strip() or "[Untitled]"
        creators = [
            creator_name
            for creator_name in (_normalize_creator(item) for item in (data.get("creators") or []))
            if creator_name
        ]
        collection_keys = [
            str(collection_key).strip()
            for collection_key in (data.get("collections") or [])
            if str(collection_key).strip()
        ]
        children = client.fetch_item_children(item_key)
        attachment = self._select_pdf_attachment(
            children=children,
            previous_attachment_key=str(previous_item.get("attachment_key") or "").strip() if previous_item else None,
        )

        preserved_state = self._resolve_processing_state(previous_item, attachment)

        return {
            "item_key": item_key,
            "version": self._coerce_version(entry.get("version") or data.get("version")),
            "title": title,
            "item_type": item_type or None,
            "creators": creators,
            "creator_records": data.get("creators") if isinstance(data.get("creators"), list) else [],
            "year": _extract_year(data.get("date")),
            "collection_keys": collection_keys,
            "publication_title": _optional_string(
                data.get("publicationTitle") or data.get("proceedingsTitle") or data.get("bookTitle")
            ),
            "publisher": _optional_string(data.get("publisher")),
            "volume": _optional_string(data.get("volume")),
            "issue": _optional_string(data.get("issue")),
            "pages": _optional_string(data.get("pages")),
            "doi": _optional_string(data.get("DOI")),
            "isbn": _optional_string(data.get("ISBN")),
            "pmid": _optional_string(data.get("PMID")),
            "language": _optional_string(data.get("language")),
            "abstract": _optional_string(data.get("abstractNote")),
            "url": _optional_string(data.get("url")),
            "attachment_key": attachment.get("attachment_key") if attachment else None,
            "attachment_filename": attachment.get("attachment_filename") if attachment else None,
            "attachment_content_type": attachment.get("attachment_content_type") if attachment else None,
            "has_pdf_attachment": bool(attachment),
            "processing_status": preserved_state["processing_status"],
            "pdf_hash": preserved_state["pdf_hash"],
            "highlight_count": preserved_state["highlight_count"],
            "processing_error": preserved_state["processing_error"],
        }

    def _select_pdf_attachment(
        self,
        *,
        children: List[Dict[str, Any]],
        previous_attachment_key: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        compatible_attachments: List[Dict[str, Any]] = []
        for child in children:
            data = _extract_data(child)
            if str(data.get("itemType") or "").strip() != "attachment":
                continue

            link_mode = str(data.get("linkMode") or "").strip()
            content_type = str(data.get("contentType") or "").strip().lower()
            filename = str(data.get("filename") or "").strip()
            is_pdf = content_type == "application/pdf" or filename.lower().endswith(".pdf")
            if not is_pdf or link_mode not in COMPATIBLE_ATTACHMENT_LINK_MODES:
                continue

            compatible_attachments.append(
                {
                    "attachment_key": str(child.get("key") or data.get("key") or "").strip(),
                    "attachment_filename": filename or f"{data.get('key')}.pdf",
                    "attachment_content_type": content_type or None,
                    "link_mode": link_mode,
                }
            )

        if not compatible_attachments:
            return None

        if previous_attachment_key:
            for attachment in compatible_attachments:
                if attachment["attachment_key"] == previous_attachment_key:
                    return attachment

        compatible_attachments.sort(
            key=lambda attachment: (
                ATTACHMENT_PRIORITY.get(attachment.get("link_mode") or "", 99),
                str(attachment.get("attachment_filename") or "").lower(),
                str(attachment.get("attachment_key") or "").lower(),
            )
        )
        return compatible_attachments[0]

    def _resolve_processing_state(
        self,
        previous_item: Optional[Dict[str, Any]],
        attachment: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        if not attachment:
            return {
                "processing_status": "missing_attachment",
                "pdf_hash": None,
                "highlight_count": 0,
                "processing_error": None,
            }

        if previous_item:
            previous_attachment_key = str(previous_item.get("attachment_key") or "").strip()
            same_attachment = previous_attachment_key == attachment.get("attachment_key")
            if same_attachment:
                previous_status = str(previous_item.get("processing_status") or "").strip()
                previous_pdf_hash = str(previous_item.get("pdf_hash") or "").strip() or None
                previous_highlight_count = int(previous_item.get("highlight_count") or 0)
                previous_error = _optional_string(previous_item.get("processing_error"))
                return {
                    "processing_status": self._normalize_processing_status(
                        previous_status,
                        pdf_hash=previous_pdf_hash,
                        highlight_count=previous_highlight_count,
                    ),
                    "pdf_hash": previous_pdf_hash,
                    "highlight_count": previous_highlight_count,
                    "processing_error": previous_error,
                }

        return {
            "processing_status": "indexed",
            "pdf_hash": None,
            "highlight_count": 0,
            "processing_error": None,
        }

    def _normalize_processing_status(
        self,
        previous_status: str,
        *,
        pdf_hash: Optional[str],
        highlight_count: int,
    ) -> str:
        return normalize_zotero_processing_status(
            previous_status,
            pdf_hash=pdf_hash,
            highlight_count=highlight_count,
            has_pdf_attachment=True,
        )

    def _build_sync_response(self, snapshot: Dict[str, Any], *, status: str) -> Dict[str, Any]:
        summary = get_zotero_processing_summary(snapshot)
        return {
            "provider": "zotero",
            "status": status,
            "library_id": str(snapshot.get("library_id") or ""),
            "last_synced_at": snapshot.get("synced_at"),
            "collections_synced": len(snapshot.get("collections") or []),
            "items_synced": len(snapshot.get("items") or []),
            **summary,
        }

    @staticmethod
    def _coerce_version(value: Any) -> int:
        try:
            return max(0, int(value or 0))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _chunked(values: Sequence[str], size: int):
        for index in range(0, len(values), size):
            yield values[index:index + size]

    def _infer_snapshot_library_version(self, snapshot: Dict[str, Any]) -> int:
        collections = snapshot.get("collections") if isinstance(snapshot.get("collections"), list) else []
        items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []
        max_collection_version = max((self._coerce_version(collection.get("version")) for collection in collections), default=0)
        max_item_version = max((self._coerce_version(item.get("version")) for item in items), default=0)
        return max(max_collection_version, max_item_version)


zotero_sync_service = ZoteroSyncService()
