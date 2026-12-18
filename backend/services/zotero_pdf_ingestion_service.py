import logging
import os
import tempfile
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from backend.repositories.workspace_state import (
    get_zotero_processing_summary,
    load_zotero_snapshot,
    update_zotero_snapshot,
)
from backend.services.highlight_normalization import normalize_highlight_for_api
from backend.services.highlight_store import load_highlights_store, save_highlights_store
from backend.services.pdf_content import find_pdf_path_by_hash
from backend.services.pdf_processor import PdfBatchFile, pdf_processor_service
from backend.services.zotero_annotations_service import convert_zotero_annotations_to_highlights
from backend.services.zotero_api import ZoteroApiClient, ZoteroApiError
from backend.services.zotero_connection_service import (
    ensure_active_zotero_credentials,
    zotero_connection_service,
)


logger = logging.getLogger(__name__)

ZOTERO_LOADING_STATUSES = {"annotations_loading", "materializing"}
ZOTERO_ANNOTATIONS_READY_STATUSES = {"annotations_loaded", "materialized"}


@dataclass
class ZoteroAttachmentCandidate:
    item_key: str
    title: str
    attachment_key: str
    attachment_filename: str
    pdf_hash: Optional[str]


class ZoteroPdfIngestionService:
    def is_processing(self) -> bool:
        snapshot = load_zotero_snapshot()
        summary = get_zotero_processing_summary(snapshot)
        return bool(summary.get("processing_in_progress"))

    def load_collection_highlights(self, collection_key: str) -> Dict[str, Any]:
        snapshot = load_zotero_snapshot()
        candidates = self._collect_collection_candidates(snapshot, collection_key)
        store_path, existing_highlights = load_highlights_store()
        highlights_by_attachment = self._group_highlights_by_attachment(existing_highlights)
        items_by_key = {
            str(item.get("item_key") or "").strip(): item
            for item in (snapshot.get("items") if isinstance(snapshot.get("items"), list) else [])
            if str(item.get("item_key") or "").strip()
        }
        dirty_store = False
        attachment_keys: Set[str] = set()
        loaded_item_keys: List[str] = []
        candidates_to_fetch: List[Tuple[ZoteroAttachmentCandidate, Dict[str, Any]]] = []

        for candidate in candidates:
            attachment_keys.add(candidate.attachment_key)
            snapshot_item = items_by_key.get(candidate.item_key, {})
            attachment_highlights = highlights_by_attachment.get(candidate.attachment_key, [])
            if self._is_attachment_cached(
                attachment_highlights=attachment_highlights,
                snapshot_item=snapshot_item,
                pdf_hash=candidate.pdf_hash,
                fallback_status="indexed",
            ):
                loaded_item_keys.append(candidate.item_key)
                continue
            candidates_to_fetch.append((candidate, snapshot_item))

        if not candidates_to_fetch:
            self._refresh_connection_status()
            highlights = [
                normalize_highlight_for_api(highlight)
                for highlight in existing_highlights
                if str(highlight.get("zotero_attachment_key") or "").strip() in attachment_keys
            ]
            return {
                "collection_key": collection_key,
                "item_count": len(candidates),
                "items_loaded": len(loaded_item_keys),
                "highlights": highlights,
                "highlight_count": len(highlights),
            }

        credentials = self._require_credentials()
        client = ZoteroApiClient(api_key=credentials.api_key, user_id=credentials.user_id)

        for candidate, _snapshot_item in candidates_to_fetch:
            self._update_item_state(candidate.item_key, processing_status="annotations_loading", processing_error=None)
            try:
                annotations = client.fetch_attachment_annotations(candidate.attachment_key)
                highlights = convert_zotero_annotations_to_highlights(
                    annotations=annotations,
                    pdf_hash=candidate.pdf_hash,
                    source_name=candidate.title,
                    zotero_item_key=candidate.item_key,
                    zotero_attachment_key=candidate.attachment_key,
                    stable_id_prefix=f"zotero-{candidate.attachment_key}",
                )
                existing_highlights = self._merge_highlights_for_attachment(
                    existing_highlights,
                    highlights,
                    attachment_key=candidate.attachment_key,
                )
                highlights_by_attachment[candidate.attachment_key] = list(highlights)
                dirty_store = True
                loaded_item_keys.append(candidate.item_key)
                self._update_item_state(
                    candidate.item_key,
                    processing_status="materialized" if candidate.pdf_hash else "annotations_loaded",
                    highlight_count=len(highlights),
                    processing_error=None,
                )
            except Exception as exc:
                logger.warning("[zotero] Error cargando annotations para %s: %s", candidate.item_key, exc)
                self._update_item_state(
                    candidate.item_key,
                    processing_status="annotations_failed",
                    processing_error=str(exc),
                )

        if dirty_store:
            save_highlights_store(store_path, existing_highlights)

        self._refresh_connection_status()
        highlights = [
            normalize_highlight_for_api(highlight)
            for highlight in existing_highlights
            if str(highlight.get("zotero_attachment_key") or "").strip() in attachment_keys
        ]
        return {
            "collection_key": collection_key,
            "item_count": len(candidates),
            "items_loaded": len(loaded_item_keys),
            "highlights": highlights,
            "highlight_count": len(highlights),
        }

    def materialize_item(self, item_key: str) -> Dict[str, Any]:
        snapshot = load_zotero_snapshot()
        credentials = self._require_credentials()
        item = self._find_snapshot_item(snapshot, item_key)
        if not item:
            raise ZoteroApiError(404, "ZOTERO_ITEM_NOT_FOUND", f"No Zotero item found for key: {item_key}")

        candidate = self._candidate_from_item(item)
        if not candidate:
            raise ZoteroApiError(
                409,
                "ZOTERO_ATTACHMENT_REQUIRED",
                f"Zotero item {item_key} does not have a compatible PDF attachment.",
            )

        pdf_hash = str(candidate.pdf_hash or "").strip() or None
        if pdf_hash and find_pdf_path_by_hash(pdf_hash):
            logger.info("[zotero] Reusing materialized PDF for %s (%s)", item_key, pdf_hash)
        else:
            self._update_item_state(item_key, processing_status="materializing", processing_error=None)
            client = ZoteroApiClient(api_key=credentials.api_key, user_id=credentials.user_id)
            temp_path = None
            try:
                pdf_bytes = client.download_item_file(candidate.attachment_key)
                temp_path = self._write_temp_pdf(pdf_bytes)
                result = pdf_processor_service.register_local_pdfs(
                    [
                        PdfBatchFile(
                            source_path=temp_path,
                            processing_filename=self._build_storage_filename(candidate.attachment_key),
                            storage_filename=self._build_storage_filename(candidate.attachment_key),
                            display_name=candidate.title,
                            stable_id_prefix=f"zotero-{candidate.attachment_key}",
                            zotero_item_key=candidate.item_key,
                            zotero_attachment_key=candidate.attachment_key,
                        )
                    ],
                    prewarm_content_cache=False,
                    ensure_block_index=True,
                    prime_outline=True,
                    zotero_items_by_item_key={candidate.item_key: item},
                )
                processed_pdfs = result.get("processed_pdfs") or []
                first_processed = processed_pdfs[0] if processed_pdfs else None
                if not first_processed:
                    raise RuntimeError("No se pudo materializar el PDF de Zotero.")
                pdf_hash = str(first_processed.get("pdf_hash") or "").strip() or None
                if not pdf_hash:
                    raise RuntimeError("No se pudo obtener el pdf_hash del PDF materializado.")
            except ZoteroApiError:
                self._update_item_state(
                    item_key,
                    processing_status="materialization_failed",
                    processing_error="Could not download the Zotero PDF attachment.",
                )
                raise
            except Exception as exc:
                logger.warning("[zotero] Error materializando %s: %s", item_key, exc)
                self._update_item_state(
                    item_key,
                    processing_status="materialization_failed",
                    processing_error=str(exc),
                )
                raise ZoteroApiError(500, "ZOTERO_MATERIALIZATION_FAILED", str(exc)) from exc
            finally:
                if temp_path and os.path.exists(temp_path):
                    try:
                        os.remove(temp_path)
                    except OSError:
                        logger.warning("[zotero] No se pudo borrar temporal %s", temp_path)

        highlight_count = 0
        annotation_error: Optional[str] = None
        try:
            highlight_count = self._ensure_item_annotations_loaded(
                item_key=item_key,
                title=candidate.title,
                attachment_key=candidate.attachment_key,
                pdf_hash=pdf_hash,
                credentials=credentials,
                force_refresh=False,
            )
        except Exception as exc:
            annotation_error = str(exc)
            logger.warning("[zotero] Error cargando annotations tras materialize de %s: %s", item_key, exc)

        self._update_item_state(
            item_key,
            processing_status="materialized",
            pdf_hash=pdf_hash,
            highlight_count=highlight_count,
            processing_error=annotation_error,
        )
        self._refresh_connection_status()
        return {
            "item_key": item_key,
            "attachment_key": candidate.attachment_key,
            "pdf_hash": pdf_hash,
            "highlight_count": highlight_count,
            "source": candidate.title,
        }

    def get_item_metadata(self, item_key: str) -> Dict[str, Any]:
        snapshot = load_zotero_snapshot()
        item = self._find_snapshot_item(snapshot, item_key)
        if not item:
            raise ZoteroApiError(404, "ZOTERO_ITEM_NOT_FOUND", f"No Zotero item found for key: {item_key}")

        return {
            "item_key": item_key,
            "attachment_key": self._optional_string(item.get("attachment_key")),
            "metadata": {
                "title": self._optional_string(item.get("title")),
                "creators": self._normalize_creator_records(item.get("creator_records")),
                "year": self._safe_int(item.get("year")),
                "publication_title": self._optional_string(item.get("publication_title")),
                "doi": self._optional_string(item.get("doi")),
                "isbn": self._optional_string(item.get("isbn")),
                "pmid": self._optional_string(item.get("pmid")),
                "url": self._optional_string(item.get("url")),
            },
        }

    def _ensure_item_annotations_loaded(
        self,
        *,
        item_key: str,
        title: str,
        attachment_key: str,
        pdf_hash: Optional[str],
        credentials: Any,
        force_refresh: bool = False,
    ) -> int:
        store_path, existing_highlights = load_highlights_store()
        existing_count = self._attachment_highlight_count(existing_highlights, attachment_key)
        if not force_refresh and existing_count > 0 and self._attachment_has_pdf_hash(existing_highlights, attachment_key, pdf_hash):
            return existing_count

        client = ZoteroApiClient(api_key=credentials.api_key, user_id=credentials.user_id)
        annotations = client.fetch_attachment_annotations(attachment_key)
        highlights = convert_zotero_annotations_to_highlights(
            annotations=annotations,
            pdf_hash=pdf_hash,
            source_name=title,
            zotero_item_key=item_key,
            zotero_attachment_key=attachment_key,
            stable_id_prefix=f"zotero-{attachment_key}",
        )
        merged_highlights = self._merge_highlights_for_attachment(
            existing_highlights,
            highlights,
            attachment_key=attachment_key,
        )
        save_highlights_store(store_path, merged_highlights)
        return len(highlights)

    def _collect_collection_candidates(
        self,
        snapshot: Dict[str, Any],
        collection_key: str,
    ) -> List[ZoteroAttachmentCandidate]:
        items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []
        if collection_key == "uncategorized":
            selected_items = [item for item in items if not (item.get("collection_keys") or [])]
            return [candidate for candidate in (self._candidate_from_item(item) for item in selected_items) if candidate]

        collections = snapshot.get("collections") if isinstance(snapshot.get("collections"), list) else []
        descendant_keys = self._collect_descendant_collection_keys(collections, collection_key)
        selected_items = []
        for item in items:
            item_collection_keys = {
                str(value).strip()
                for value in (item.get("collection_keys") or [])
                if str(value).strip()
            }
            if item_collection_keys & descendant_keys:
                selected_items.append(item)
        return [candidate for candidate in (self._candidate_from_item(item) for item in selected_items) if candidate]

    def _collect_descendant_collection_keys(
        self,
        collections: Sequence[Dict[str, Any]],
        root_key: str,
    ) -> Set[str]:
        existing_keys = {
            str(collection.get("collection_key") or "").strip()
            for collection in collections
            if str(collection.get("collection_key") or "").strip()
        }
        if root_key not in existing_keys:
            raise ZoteroApiError(404, "ZOTERO_COLLECTION_NOT_FOUND", f"No Zotero collection found for key: {root_key}")

        children_by_parent: Dict[str, List[str]] = {}
        for collection in collections:
            collection_key = str(collection.get("collection_key") or "").strip()
            if not collection_key:
                continue
            parent_key = str(collection.get("parent_collection_key") or "").strip()
            children_by_parent.setdefault(parent_key, []).append(collection_key)

        stack = [root_key]
        descendant_keys: Set[str] = set()
        while stack:
            current = stack.pop()
            if current in descendant_keys:
                continue
            descendant_keys.add(current)
            stack.extend(children_by_parent.get(current, []))
        return descendant_keys

    def _candidate_from_item(self, item: Dict[str, Any]) -> Optional[ZoteroAttachmentCandidate]:
        attachment_key = self._optional_string(item.get("attachment_key"))
        if not attachment_key:
            return None
        attachment_filename = self._optional_string(item.get("attachment_filename")) or f"{attachment_key}.pdf"
        return ZoteroAttachmentCandidate(
            item_key=str(item.get("item_key") or "").strip(),
            title=self._optional_string(item.get("title")) or attachment_filename,
            attachment_key=attachment_key,
            attachment_filename=attachment_filename,
            pdf_hash=self._optional_string(item.get("pdf_hash")),
        )

    def _attachment_highlight_count(self, highlights: List[Dict[str, Any]], attachment_key: str) -> int:
        return sum(
            1
            for highlight in highlights
            if str(highlight.get("zotero_attachment_key") or "").strip() == attachment_key
        )

    def _group_highlights_by_attachment(
        self,
        highlights: List[Dict[str, Any]],
    ) -> Dict[str, List[Dict[str, Any]]]:
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for highlight in highlights:
            attachment_key = str(highlight.get("zotero_attachment_key") or "").strip()
            if not attachment_key:
                continue
            grouped.setdefault(attachment_key, []).append(highlight)
        return grouped

    def _is_attachment_cached(
        self,
        *,
        attachment_highlights: List[Dict[str, Any]],
        snapshot_item: Dict[str, Any],
        pdf_hash: Optional[str],
        fallback_status: str,
    ) -> bool:
        processing_error = str(snapshot_item.get("processing_error") or "").strip()
        if processing_error:
            return False

        if attachment_highlights and self._attachment_highlights_match_pdf_hash(attachment_highlights, pdf_hash):
            return True

        try:
            expected_highlight_count = max(0, int(snapshot_item.get("highlight_count") or 0))
        except (TypeError, ValueError):
            expected_highlight_count = 0

        raw_status = str(snapshot_item.get("processing_status") or "").strip()
        status = raw_status or fallback_status

        return (
            not attachment_highlights
            and expected_highlight_count == 0
            and status in ZOTERO_ANNOTATIONS_READY_STATUSES
        )

    def _attachment_highlights_match_pdf_hash(
        self,
        attachment_highlights: List[Dict[str, Any]],
        pdf_hash: Optional[str],
    ) -> bool:
        if not attachment_highlights:
            return False

        normalized_hash = str(pdf_hash or "").strip()
        if not normalized_hash:
            return True

        return all(
            str(highlight.get("pdf_hash") or "").strip() == normalized_hash
            for highlight in attachment_highlights
        )

    def _attachment_has_pdf_hash(
        self,
        highlights: List[Dict[str, Any]],
        attachment_key: str,
        pdf_hash: Optional[str],
    ) -> bool:
        normalized_hash = str(pdf_hash or "").strip()
        if not normalized_hash:
            return self._attachment_highlight_count(highlights, attachment_key) > 0
        matching = [
            highlight
            for highlight in highlights
            if str(highlight.get("zotero_attachment_key") or "").strip() == attachment_key
        ]
        if not matching:
            return False
        return all(str(highlight.get("pdf_hash") or "").strip() == normalized_hash for highlight in matching)

    def _merge_highlights_for_attachment(
        self,
        existing_highlights: List[Dict[str, Any]],
        highlights: List[Dict[str, Any]],
        *,
        attachment_key: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        processed_attachment_keys = {
            str(highlight.get("zotero_attachment_key") or "").strip()
            for highlight in highlights
            if str(highlight.get("zotero_attachment_key") or "").strip()
        }
        if attachment_key:
            processed_attachment_keys.add(str(attachment_key).strip())

        if processed_attachment_keys:
            merged = [
                highlight
                for highlight in existing_highlights
                if str(highlight.get("zotero_attachment_key") or "").strip() not in processed_attachment_keys
            ]
            merged.extend(highlights)
            return merged

        existing_ids = {highlight.get("id") for highlight in existing_highlights if highlight.get("id")}
        new_highlights = [highlight for highlight in highlights if highlight.get("id") not in existing_ids]
        return existing_highlights + new_highlights

    def _write_temp_pdf(self, pdf_bytes: bytes) -> str:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp_file:
            temp_file.write(pdf_bytes)
            return temp_file.name

    def _build_storage_filename(self, attachment_key: str) -> str:
        return f"zotero_{attachment_key}.pdf"

    def _update_item_state(self, item_key: str, **updates: Any) -> Dict[str, Any]:
        def mutator(snapshot: Dict[str, Any]) -> None:
            items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []
            for item in items:
                if str(item.get("item_key") or "").strip() != item_key:
                    continue
                item.update(updates)
                break

        return update_zotero_snapshot(mutator)

    def _refresh_connection_status(self) -> None:
        snapshot = load_zotero_snapshot()
        summary = get_zotero_processing_summary(snapshot)
        next_status = "processing" if summary["processing_in_progress"] else "connected"
        zotero_connection_service.update_status(
            status=next_status,
            last_error=None,
            last_synced_at=snapshot.get("synced_at"),
            library_id=snapshot.get("library_id"),
        )

    def _find_snapshot_item(self, snapshot: Dict[str, Any], item_key: str) -> Optional[Dict[str, Any]]:
        items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []
        for item in items:
            if str(item.get("item_key") or "").strip() == item_key:
                return item
        return None

    def _require_credentials(self):
        credentials = ensure_active_zotero_credentials()
        if credentials:
            return credentials
        raise ZoteroApiError(
            409,
            "ZOTERO_RECONNECT_REQUIRED",
            "Reconnect Zotero with your read-only API key to access the library.",
        )

    def _normalize_creator_records(self, creator_records: Any) -> List[Dict[str, str]]:
        if not isinstance(creator_records, list):
            return []
        normalized: List[Dict[str, str]] = []
        for creator in creator_records:
            if not isinstance(creator, dict):
                continue
            literal = self._optional_string(creator.get("name"))
            if literal:
                normalized.append({"literal": literal})
                continue
            family = self._optional_string(creator.get("lastName"))
            given = self._optional_string(creator.get("firstName"))
            if family or given:
                payload: Dict[str, str] = {}
                if family:
                    payload["family"] = family
                if given:
                    payload["given"] = given
                normalized.append(payload)
        return normalized

    def _optional_string(self, value: Any) -> Optional[str]:
        cleaned = str(value or "").strip()
        return cleaned or None

    def _safe_int(self, value: Any) -> Optional[int]:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None


zotero_pdf_ingestion_service = ZoteroPdfIngestionService()
