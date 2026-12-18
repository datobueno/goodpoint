from __future__ import annotations

from typing import Any, Dict, List, Optional


ZOTERO_TO_CSL_TYPE = {
    "journalArticle": "article-journal",
    "conferencePaper": "paper-conference",
    "book": "book",
    "bookSection": "chapter",
    "thesis": "thesis",
    "webpage": "webpage",
    "report": "report",
    "dataset": "dataset",
}


def _string(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    return text or None


def _year_to_csl_issued(value: Any) -> Optional[Dict[str, List[List[int]]]]:
    try:
        year = int(value)
    except (TypeError, ValueError):
        return None
    return {"date-parts": [[year]]}


def _normalize_creators(creators: Any) -> List[Dict[str, str]]:
    normalized: List[Dict[str, str]] = []
    if not isinstance(creators, list):
        return normalized

    for creator in creators:
        if not isinstance(creator, dict):
            continue
        literal = _string(creator.get("literal"))
        family = _string(creator.get("family"))
        given = _string(creator.get("given"))
        if literal:
            normalized.append({"literal": literal})
            continue
        if family or given:
            payload: Dict[str, str] = {}
            if family:
                payload["family"] = family
            if given:
                payload["given"] = given
            normalized.append(payload)
    return normalized


def _infer_csl_type(metadata_record: Dict[str, Any]) -> str:
    item_type = _string(metadata_record.get("item_type"))
    if item_type and item_type in ZOTERO_TO_CSL_TYPE:
        return ZOTERO_TO_CSL_TYPE[item_type]
    if _string(metadata_record.get("isbn")):
        return "book"
    if _string(metadata_record.get("publication_title")):
        return "article-journal"
    return "article"


def build_csl_json(metadata_record: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    title = _string(metadata_record.get("title"))
    creators = _normalize_creators(metadata_record.get("creators"))
    issued = _year_to_csl_issued(metadata_record.get("year"))
    publication_title = _string(metadata_record.get("publication_title"))
    doi = _string(metadata_record.get("doi"))
    isbn = _string(metadata_record.get("isbn"))
    pmid = _string(metadata_record.get("pmid"))
    url = _string(metadata_record.get("url"))

    if not any([title, creators, issued, doi, isbn, pmid, url, publication_title]):
        return None

    csl_json: Dict[str, Any] = {
        "type": _infer_csl_type(metadata_record),
    }
    if title:
        csl_json["title"] = title
    if creators:
        csl_json["author"] = creators
    if issued:
        csl_json["issued"] = issued
    if publication_title:
        csl_json["container-title"] = publication_title
    if _string(metadata_record.get("publisher")):
        csl_json["publisher"] = _string(metadata_record.get("publisher"))
    if _string(metadata_record.get("volume")):
        csl_json["volume"] = _string(metadata_record.get("volume"))
    if _string(metadata_record.get("issue")):
        csl_json["issue"] = _string(metadata_record.get("issue"))
    if _string(metadata_record.get("pages")):
        csl_json["page"] = _string(metadata_record.get("pages"))
    if doi:
        csl_json["DOI"] = doi
    if isbn:
        csl_json["ISBN"] = isbn
    if pmid:
        csl_json["PMID"] = pmid
    if url:
        csl_json["URL"] = url
    if _string(metadata_record.get("abstract")):
        csl_json["abstract"] = _string(metadata_record.get("abstract"))
    if _string(metadata_record.get("language")):
        csl_json["language"] = _string(metadata_record.get("language"))
    return csl_json
