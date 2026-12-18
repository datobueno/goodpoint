import logging
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

from backend.repositories.workspace_state import load_zotero_snapshot
from backend.services.highlight_store import load_sources_index
from backend.services.zotero_api import ZoteroApiError
from backend.services.zotero_pdf_ingestion_service import zotero_pdf_ingestion_service


logger = logging.getLogger(__name__)

SCOPE_TYPE_FOLDER = "folder"
SCOPE_TYPE_FILE = "file"


def parse_scope_keys_param(value: Optional[str]) -> List[str]:
    if not value:
        return []
    seen = set()
    keys: List[str] = []
    for part in value.split(","):
        cleaned = str(part or "").strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        keys.append(cleaned)
    return keys


class SearchScopeService:
    def list_scopes(
        self,
        *,
        query: str = "",
        scope_types: Optional[Sequence[str]] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        normalized_query = query.strip().casefold()
        allowed_types = {value.strip().lower() for value in (scope_types or []) if str(value).strip()}
        if not allowed_types:
            allowed_types = {SCOPE_TYPE_FOLDER, SCOPE_TYPE_FILE}

        scopes: List[Dict[str, Any]] = []
        if SCOPE_TYPE_FOLDER in allowed_types:
            scopes.extend(self._list_folder_scopes())
        if SCOPE_TYPE_FILE in allowed_types:
            scopes.extend(self._list_file_scopes())

        if normalized_query:
            scopes = [
                scope
                for scope in scopes
                if normalized_query in str(scope.get("label") or "").casefold()
            ]

        scopes.sort(key=lambda scope: (str(scope.get("type") or ""), str(scope.get("label") or "").casefold()))
        return scopes[: max(1, min(limit, 200))]

    def resolve_scope_filters(self, scope_keys: Sequence[str]) -> Dict[str, Set[str]]:
        pdf_hashes: Set[str] = set()
        source_labels: Set[str] = set()
        zotero_item_keys: Set[str] = set()
        root_collection_keys: Set[str] = set()

        source_index = load_sources_index()
        file_scope_map = {
            f"{SCOPE_TYPE_FILE}:{str(source.get('pdf_hash') or '').strip()}": source
            for source in source_index
            if str(source.get("pdf_hash") or "").strip()
        }
        file_scope_map_by_hash = {
            str(source.get("pdf_hash") or "").strip(): source
            for source in source_index
            if str(source.get("pdf_hash") or "").strip()
        }

        snapshot = load_zotero_snapshot()
        collections = snapshot.get("collections") if isinstance(snapshot.get("collections"), list) else []
        items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []
        collection_key_set = {
            str(collection.get("collection_key") or "").strip()
            for collection in collections
            if str(collection.get("collection_key") or "").strip()
        }

        for raw_scope_key in scope_keys:
            scope_key = str(raw_scope_key or "").strip()
            if not scope_key:
                continue

            if scope_key.startswith(f"{SCOPE_TYPE_FILE}:"):
                source = file_scope_map.get(scope_key)
                if not source:
                    continue
                pdf_hash = str(source.get("pdf_hash") or "").strip()
                source_label = str(source.get("source") or "").strip()
                if pdf_hash:
                    pdf_hashes.add(pdf_hash)
                if source_label:
                    source_labels.add(source_label)
                continue

            normalized_collection_key = ""
            if scope_key.startswith(f"{SCOPE_TYPE_FOLDER}:"):
                normalized_collection_key = scope_key.split(":", 1)[1].strip()
            elif scope_key in collection_key_set:
                normalized_collection_key = scope_key

            if normalized_collection_key:
                root_collection_keys.add(normalized_collection_key)
                descendant_keys = self._collect_descendant_collection_keys(collections, normalized_collection_key)
                for item in items:
                    item_collection_keys = {
                        str(value).strip()
                        for value in (item.get("collection_keys") or [])
                        if str(value).strip()
                    }
                    if not (item_collection_keys & descendant_keys):
                        continue
                    item_key = str(item.get("item_key") or "").strip()
                    pdf_hash = str(item.get("pdf_hash") or "").strip()
                    if item_key:
                        zotero_item_keys.add(item_key)
                    if pdf_hash:
                        pdf_hashes.add(pdf_hash)
                continue

            source = file_scope_map_by_hash.get(scope_key)
            if source:
                pdf_hash = str(source.get("pdf_hash") or "").strip()
                source_label = str(source.get("source") or "").strip()
                if pdf_hash:
                    pdf_hashes.add(pdf_hash)
                if source_label:
                    source_labels.add(source_label)

        return {
            "pdf_hashes": pdf_hashes,
            "source_labels": source_labels,
            "zotero_item_keys": zotero_item_keys,
            "root_collection_keys": root_collection_keys,
        }

    def prime_folder_scopes(self, collection_keys: Iterable[str]) -> None:
        for raw_collection_key in collection_keys:
            collection_key = str(raw_collection_key or "").strip()
            if not collection_key:
                continue
            try:
                zotero_pdf_ingestion_service.load_collection_highlights(collection_key)
            except ZoteroApiError as exc:
                logger.warning(
                    "[search_scope] Could not prime Zotero collection %s: %s",
                    collection_key,
                    exc.message,
                )
            except Exception as exc:
                logger.warning(
                    "[search_scope] Unexpected error priming Zotero collection %s: %s",
                    collection_key,
                    exc,
                )

    def _list_folder_scopes(self) -> List[Dict[str, Any]]:
        snapshot = load_zotero_snapshot()
        collections = snapshot.get("collections") if isinstance(snapshot.get("collections"), list) else []
        items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []
        descendant_count_by_collection = self._build_collection_item_count_map(collections, items)

        return [
            {
                "key": f"{SCOPE_TYPE_FOLDER}:{collection_key}",
                "type": SCOPE_TYPE_FOLDER,
                "label": str(collection.get("name") or "Untitled collection"),
                "item_count": descendant_count_by_collection.get(collection_key, 0),
            }
            for collection in collections
            if (collection_key := str(collection.get("collection_key") or "").strip())
        ]

    def _list_file_scopes(self) -> List[Dict[str, Any]]:
        scopes: List[Dict[str, Any]] = []
        for source in load_sources_index():
            pdf_hash = str(source.get("pdf_hash") or "").strip()
            label = str(source.get("source") or "").strip()
            if not pdf_hash or not label:
                continue
            scopes.append(
                {
                    "key": f"{SCOPE_TYPE_FILE}:{pdf_hash}",
                    "type": SCOPE_TYPE_FILE,
                    "label": label,
                    "highlight_count": int(source.get("highlight_count") or 0),
                    "pdf_hash": pdf_hash,
                }
            )
        return scopes

    def _collect_descendant_collection_keys(
        self,
        collections: Sequence[Dict[str, Any]],
        root_key: str,
    ) -> Set[str]:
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

    def _build_collection_item_count_map(
        self,
        collections: Sequence[Dict[str, Any]],
        items: Sequence[Dict[str, Any]],
    ) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for collection in collections:
            collection_key = str(collection.get("collection_key") or "").strip()
            if not collection_key:
                continue
            descendant_keys = self._collect_descendant_collection_keys(collections, collection_key)
            counts[collection_key] = sum(
                1
                for item in items
                if {
                    str(value).strip()
                    for value in (item.get("collection_keys") or [])
                    if str(value).strip()
                }
                & descendant_keys
            )
        return counts


search_scope_service = SearchScopeService()
