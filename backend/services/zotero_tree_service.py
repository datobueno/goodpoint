from typing import Any, Dict, List, Tuple

from backend.repositories.workspace_state import load_zotero_snapshot, normalize_zotero_processing_status
from backend.services.zotero_connection_service import zotero_connection_service


PROCESSING_STATES = {"annotations_loading", "materializing"}
READY_STATES = {"annotations_loaded", "materialized"}


def _sort_key(value: str) -> str:
    return str(value or "").strip().lower()


class ZoteroTreeService:
    def get_tree(self) -> Dict[str, Any]:
        connection = zotero_connection_service.get_status()
        snapshot = load_zotero_snapshot()
        return {
            "status": connection.get("status") or "disconnected",
            "last_synced_at": connection.get("last_synced_at"),
            "nodes": self.build_tree(snapshot),
        }

    def build_tree(self, snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
        collections = snapshot.get("collections") if isinstance(snapshot.get("collections"), list) else []
        items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []

        collection_map = {
            str(collection.get("collection_key") or ""): collection
            for collection in collections
            if str(collection.get("collection_key") or "").strip()
        }

        child_collections: Dict[str, List[Dict[str, Any]]] = {}
        for collection in collections:
            parent_key = str(collection.get("parent_collection_key") or "").strip()
            child_collections.setdefault(parent_key, []).append(collection)

        items_by_collection: Dict[str, List[Dict[str, Any]]] = {}
        uncategorized_items: List[Dict[str, Any]] = []
        for item in items:
            item_collection_keys = [
                key
                for key in (
                    str(collection_key).strip()
                    for collection_key in (item.get("collection_keys") or [])
                )
                if key in collection_map
            ]
            if not item_collection_keys:
                uncategorized_items.append(item)
                continue

            for collection_key in item_collection_keys:
                items_by_collection.setdefault(collection_key, []).append(item)

        for collection_key in child_collections:
            child_collections[collection_key].sort(key=lambda item: _sort_key(item.get("name") or ""))
        for collection_key in items_by_collection:
            items_by_collection[collection_key].sort(key=lambda item: _sort_key(item.get("title") or ""))
        uncategorized_items.sort(key=lambda item: _sort_key(item.get("title") or ""))

        top_level_nodes = [
            self._build_collection_node(collection, child_collections, items_by_collection)
            for collection in child_collections.get("", [])
        ]

        if uncategorized_items:
            uncategorized_children = [self._build_item_node(item) for item in uncategorized_items]
            uncategorized_counts = self._aggregate_children(uncategorized_children)
            top_level_nodes.append(
                {
                    "type": "collection",
                    "key": "uncategorized",
                    "name": "Sin carpeta",
                    **uncategorized_counts,
                    "children": uncategorized_children,
                }
            )

        return top_level_nodes

    def _build_collection_node(
        self,
        collection: Dict[str, Any],
        child_collections: Dict[str, List[Dict[str, Any]]],
        items_by_collection: Dict[str, List[Dict[str, Any]]],
    ) -> Dict[str, Any]:
        collection_key = str(collection.get("collection_key") or "").strip()
        child_nodes: List[Dict[str, Any]] = []

        for child_collection in child_collections.get(collection_key, []):
            child_nodes.append(self._build_collection_node(child_collection, child_collections, items_by_collection))

        for item in items_by_collection.get(collection_key, []):
            child_nodes.append(self._build_item_node(item))

        counts = self._aggregate_children(child_nodes)
        return {
            "type": "collection",
            "key": collection_key,
            "name": str(collection.get("name") or "Untitled collection"),
            **counts,
            "children": child_nodes,
        }

    def _build_item_node(self, item: Dict[str, Any]) -> Dict[str, Any]:
        creators = item.get("creators") if isinstance(item.get("creators"), list) else []
        subtitle_parts: List[str] = []
        if creators:
            subtitle_parts.append(str(creators[0]))
        if item.get("year"):
            subtitle_parts.append(str(item.get("year")))
        try:
            highlight_count = max(0, int(item.get("highlight_count") or 0))
        except (TypeError, ValueError):
            highlight_count = 0

        processing_status = normalize_zotero_processing_status(
            item.get("processing_status"),
            pdf_hash=item.get("pdf_hash"),
            highlight_count=highlight_count,
            has_pdf_attachment=bool(item.get("has_pdf_attachment")),
        )

        return {
            "type": "item",
            "key": str(item.get("item_key") or ""),
            "title": str(item.get("title") or "[Untitled]"),
            "subtitle": " · ".join(part for part in subtitle_parts if part) or None,
            "item_type": item.get("item_type"),
            "has_pdf_attachment": bool(item.get("has_pdf_attachment")),
            "processing_status": processing_status,
            "url": item.get("url"),
            "attachment_key": item.get("attachment_key"),
            "pdf_hash": item.get("pdf_hash"),
            "highlight_count": highlight_count,
        }

    def _aggregate_children(self, nodes: List[Dict[str, Any]]) -> Dict[str, int]:
        item_count = 0
        processed_item_count = 0
        processing_item_count = 0
        highlight_count = 0

        for node in nodes:
            if node.get("type") == "item":
                item_count += 1
                if str(node.get("processing_status") or "") in READY_STATES:
                    processed_item_count += 1
                if str(node.get("processing_status") or "") in PROCESSING_STATES:
                    processing_item_count += 1
                try:
                    highlight_count += max(0, int(node.get("highlight_count") or 0))
                except (TypeError, ValueError):
                    continue
                continue

            item_count += int(node.get("item_count") or 0)
            processed_item_count += int(node.get("processed_item_count") or 0)
            processing_item_count += int(node.get("processing_item_count") or 0)
            highlight_count += int(node.get("highlight_count") or 0)

        return {
            "item_count": item_count,
            "processed_item_count": processed_item_count,
            "processing_item_count": processing_item_count,
            "highlight_count": highlight_count,
        }


zotero_tree_service = ZoteroTreeService()
