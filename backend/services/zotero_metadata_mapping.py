from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


def _string(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    return text or None


def _clean_identifier(value: Any) -> Optional[str]:
    text = _string(value)
    if not text:
        return None
    return text.replace("\u2013", "-").replace("\u2014", "-")


def _extract_year(value: Any) -> Optional[int]:
    match = re.search(r"\b(19|20)\d{2}\b", str(value or ""))
    if not match:
        return None
    try:
        return int(match.group(0))
    except ValueError:
        return None


def _normalize_creator_from_string(name: str) -> Optional[Dict[str, str]]:
    cleaned = _string(name)
    if not cleaned:
        return None
    if "," in cleaned:
        family, given = [part.strip() for part in cleaned.split(",", 1)]
        payload: Dict[str, str] = {}
        if family:
            payload["family"] = family
        if given:
            payload["given"] = given
        return payload or None

    parts = [part for part in cleaned.split() if part]
    if len(parts) == 1:
        return {"literal": cleaned}
    return {"given": " ".join(parts[:-1]), "family": parts[-1]}


def normalize_zotero_creators(item: Dict[str, Any]) -> List[Dict[str, str]]:
    creator_records = item.get("creator_records")
    if isinstance(creator_records, list) and creator_records:
        normalized: List[Dict[str, str]] = []
        for creator in creator_records:
            if not isinstance(creator, dict):
                continue
            literal = _string(creator.get("name"))
            if literal:
                normalized.append({"literal": literal})
                continue
            family = _string(creator.get("lastName"))
            given = _string(creator.get("firstName"))
            if family or given:
                payload: Dict[str, str] = {}
                if family:
                    payload["family"] = family
                if given:
                    payload["given"] = given
                normalized.append(payload)
        if normalized:
            return normalized

    creators = item.get("creators")
    if not isinstance(creators, list):
        return []
    return [
        creator
        for creator in (_normalize_creator_from_string(str(value or "")) for value in creators)
        if creator
    ]


def build_zotero_metadata_candidate(item: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(item, dict):
        return {}
    return {
        "title": _string(item.get("title")),
        "creators": normalize_zotero_creators(item),
        "year": _extract_year(item.get("year")),
        "publication_title": _string(item.get("publication_title")),
        "publisher": _string(item.get("publisher")),
        "volume": _string(item.get("volume")),
        "issue": _string(item.get("issue")),
        "pages": _string(item.get("pages")),
        "doi": _clean_identifier(item.get("doi")),
        "isbn": _clean_identifier(item.get("isbn")),
        "pmid": _clean_identifier(item.get("pmid")),
        "url": _string(item.get("url")),
        "item_type": _string(item.get("item_type")),
        "language": _string(item.get("language")),
        "abstract": _string(item.get("abstract")),
        "zotero_item_key": _string(item.get("item_key")),
        "zotero_attachment_key": _string(item.get("attachment_key")),
    }


def merge_zotero_metadata(canonical: Dict[str, Any], zotero_candidate: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(canonical or {})
    for field in [
        "title",
        "publication_title",
        "publisher",
        "volume",
        "issue",
        "pages",
        "doi",
        "isbn",
        "pmid",
        "url",
        "item_type",
        "language",
        "abstract",
        "zotero_item_key",
        "zotero_attachment_key",
    ]:
        value = zotero_candidate.get(field)
        if value not in (None, "", []):
            merged[field] = value

    zotero_creators = zotero_candidate.get("creators")
    if isinstance(zotero_creators, list) and zotero_creators:
        merged["creators"] = zotero_creators

    if zotero_candidate.get("year") is not None:
        merged["year"] = zotero_candidate.get("year")

    merged["extraction_source"] = "zotero"
    return merged
