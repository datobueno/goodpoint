from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

import fitz
import requests

from backend.services.pdf_content import find_pdf_path_by_hash
from backend.services.pdf_content_cache_service import pdf_content_cache_service


DOI_PATTERN = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b", re.IGNORECASE)
ISBN_PATTERN = re.compile(r"\b(?:97[89][- ]?)?\d(?:[- ]?\d){8,16}\b")
PMID_PATTERN = re.compile(r"\bPMID:\s*(\d{4,9})\b|\bPubMed\s*ID:\s*(\d{4,9})\b", re.IGNORECASE)
YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b")
NAME_SPLIT_PATTERN = re.compile(r"\s*(?:,| and | & |;)\s*")
HTTP_TIMEOUT_SECONDS = 10
HTTP_HEADERS = {
    "User-Agent": "highlights-clean/1.0 (source-metadata)",
    "Accept": "application/json",
}


def _string(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    return text or None


def _normalize_whitespace(value: Any) -> Optional[str]:
    text = _string(value)
    if not text:
        return None
    return re.sub(r"\s+", " ", text).strip()


def _clean_doi(value: Any) -> Optional[str]:
    text = _normalize_whitespace(value)
    if not text:
        return None
    text = text.rstrip(").,;:]")
    match = DOI_PATTERN.search(text)
    return match.group(0) if match else text


def _clean_isbn(value: Any) -> Optional[str]:
    text = _normalize_whitespace(value)
    if not text:
        return None
    compact = re.sub(r"[^0-9Xx]", "", text)
    if len(compact) in {10, 13}:
        return compact.upper()
    return None


def _clean_pmid(value: Any) -> Optional[str]:
    text = _normalize_whitespace(value)
    if not text:
        return None
    digits = re.sub(r"\D", "", text)
    return digits or None


def _safe_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _extract_year(value: Any) -> Optional[int]:
    match = YEAR_PATTERN.search(str(value or ""))
    if not match:
        return None
    return _safe_int(match.group(0))


def _looks_like_author_line(text: str) -> bool:
    cleaned = text.strip()
    if not cleaned:
        return False
    lower = cleaned.casefold()
    if lower.startswith("doi") or lower.startswith("abstract") or lower.startswith("keywords"):
        return False
    if len(cleaned.split()) > 20:
        return False
    capitalized = [token for token in re.split(r"\s+", cleaned) if token[:1].isupper()]
    return len(capitalized) >= 2


def _split_author_names(text: str) -> List[str]:
    parts = [part.strip() for part in NAME_SPLIT_PATTERN.split(text or "") if part.strip()]
    if parts:
        return parts
    return [text.strip()] if text and text.strip() else []


def _normalize_creator_name(name: str) -> Optional[Dict[str, str]]:
    cleaned = _normalize_whitespace(name)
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
    parts = [part for part in cleaned.split(" ") if part]
    if len(parts) == 1:
        return {"literal": cleaned}
    return {"given": " ".join(parts[:-1]), "family": parts[-1]}


def _normalize_creators(creators: Any) -> List[Dict[str, str]]:
    if not isinstance(creators, list):
        return []
    normalized: List[Dict[str, str]] = []
    for creator in creators:
        if isinstance(creator, dict):
            literal = _normalize_whitespace(creator.get("literal"))
            if literal:
                normalized.append({"literal": literal})
                continue
            family = _normalize_whitespace(creator.get("family"))
            given = _normalize_whitespace(creator.get("given"))
            if family or given:
                payload: Dict[str, str] = {}
                if family:
                    payload["family"] = family
                if given:
                    payload["given"] = given
                normalized.append(payload)
            continue
        candidate = _normalize_creator_name(str(creator or ""))
        if candidate:
            normalized.append(candidate)
    return normalized


def _normalize_candidate(candidate: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(candidate or {})
    normalized["title"] = _normalize_whitespace(candidate.get("title"))
    normalized["creators"] = _normalize_creators(candidate.get("creators"))
    normalized["year"] = _extract_year(candidate.get("year"))
    normalized["publication_title"] = _normalize_whitespace(candidate.get("publication_title"))
    normalized["publisher"] = _normalize_whitespace(candidate.get("publisher"))
    normalized["volume"] = _normalize_whitespace(candidate.get("volume"))
    normalized["issue"] = _normalize_whitespace(candidate.get("issue"))
    normalized["pages"] = _normalize_whitespace(candidate.get("pages"))
    normalized["doi"] = _clean_doi(candidate.get("doi"))
    normalized["isbn"] = _clean_isbn(candidate.get("isbn"))
    normalized["pmid"] = _clean_pmid(candidate.get("pmid"))
    normalized["url"] = _normalize_whitespace(candidate.get("url"))
    normalized["item_type"] = _normalize_whitespace(candidate.get("item_type"))
    normalized["language"] = _normalize_whitespace(candidate.get("language"))
    normalized["abstract"] = _normalize_whitespace(candidate.get("abstract"))
    return normalized


def _fill_missing_fields(base: Dict[str, Any], supplement: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base or {})
    for field in [
        "title",
        "year",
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
    ]:
        if merged.get(field) in (None, "", []):
            value = supplement.get(field)
            if value not in (None, "", []):
                merged[field] = value
    if not merged.get("creators") and supplement.get("creators"):
        merged["creators"] = supplement.get("creators")
    return merged


def _candidate_score(candidate: Dict[str, Any]) -> int:
    score = 0
    if candidate.get("title"):
        score += 3
    if candidate.get("creators"):
        score += 3
    if candidate.get("year"):
        score += 2
    if candidate.get("doi") or candidate.get("isbn") or candidate.get("pmid"):
        score += 3
    if candidate.get("publication_title"):
        score += 1
    return score


def _determine_status(candidate: Dict[str, Any], *, had_error: bool) -> str:
    title = bool(candidate.get("title"))
    creators = bool(candidate.get("creators"))
    year = bool(candidate.get("year"))
    if title and creators and year:
        return "complete"
    if _candidate_score(candidate) > 0:
        return "partial"
    return "failed" if had_error else "partial"


def _crossref_message_to_candidate(message: Dict[str, Any]) -> Dict[str, Any]:
    return _normalize_candidate(
        {
            "title": (message.get("title") or [None])[0],
            "creators": [
                {
                    "family": author.get("family"),
                    "given": author.get("given"),
                    "literal": author.get("name"),
                }
                for author in (message.get("author") or [])
                if isinstance(author, dict)
            ],
            "year": ((message.get("issued") or {}).get("date-parts") or [[None]])[0][0],
            "publication_title": (message.get("container-title") or [None])[0],
            "publisher": message.get("publisher"),
            "volume": message.get("volume"),
            "issue": message.get("issue"),
            "pages": message.get("page"),
            "doi": message.get("DOI"),
            "url": message.get("URL"),
            "item_type": message.get("type"),
            "language": message.get("language"),
            "abstract": message.get("abstract"),
        }
    )


def _pubmed_to_candidate(payload: Dict[str, Any], pmid: str) -> Dict[str, Any]:
    result = ((payload.get("result") or {}).get(pmid) or {}) if isinstance(payload, dict) else {}
    return _normalize_candidate(
        {
            "title": result.get("title"),
            "creators": [author.get("name") for author in (result.get("authors") or []) if isinstance(author, dict)],
            "year": result.get("pubdate"),
            "publication_title": result.get("fulljournalname"),
            "pages": result.get("pages"),
            "pmid": pmid,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "item_type": "journalArticle",
        }
    )


def _openlibrary_to_candidate(payload: Dict[str, Any], isbn: str) -> Dict[str, Any]:
    record = payload.get(f"ISBN:{isbn}") if isinstance(payload, dict) else None
    if not isinstance(record, dict):
        return {}
    return _normalize_candidate(
        {
            "title": record.get("title"),
            "creators": [author.get("name") for author in (record.get("authors") or []) if isinstance(author, dict)],
            "year": record.get("publish_date"),
            "publication_title": record.get("subtitle"),
            "publisher": ", ".join(
                author.get("name") for author in (record.get("publishers") or []) if isinstance(author, dict) and author.get("name")
            ) or None,
            "isbn": isbn,
            "url": (record.get("url") or None),
            "item_type": "book",
        }
    )


class SourceMetadataExtractionService:
    def extract_source_metadata(
        self,
        *,
        pdf_hash: str,
        pdf_path: Optional[str] = None,
        display_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        attempts: List[Dict[str, Any]] = []
        resolved_pdf_path = pdf_path or find_pdf_path_by_hash(pdf_hash)
        if not resolved_pdf_path:
            return {
                "metadata": {"source": display_name, "pdf_hash": pdf_hash, "extraction_source": "unavailable"},
                "status": "failed",
                "selected_strategy": "unavailable",
                "resolver_attempts": attempts,
                "error": "PDF path not found for metadata extraction.",
            }

        content = pdf_content_cache_service.get_or_build_content(
            pdf_hash,
            pdf_path=resolved_pdf_path,
        ).content

        all_text, first_page_text, front_matter_text = self._extract_text_views(content)
        has_text_layer = bool(_string(all_text))
        if not has_text_layer:
            attempts.append(
                {
                    "provider": "ocr",
                    "strategy": "best_effort",
                    "identifier": pdf_hash,
                    "status": "unavailable",
                    "error": "OCR is not configured in phase 1.",
                }
            )
        embedded_candidate = self.read_embedded_pdf_metadata(resolved_pdf_path)
        heuristic_candidate = self.build_first_page_metadata_candidate(first_page_text)
        # Restrict identifier extraction to the document front matter so we do
        # not mistake bibliography DOIs/ISBNs/PMIDs for the source itself.
        identifier_candidates = self.detect_identifier_candidates(front_matter_text)
        resolved_candidate, selected_strategy = self.resolve_identifier_metadata(
            identifier_candidates=identifier_candidates,
            title_hint=heuristic_candidate.get("title") or embedded_candidate.get("title"),
            attempts=attempts,
        )

        selected_candidate = resolved_candidate or embedded_candidate or heuristic_candidate
        selected_strategy = selected_strategy or (
            "embedded_pdf"
            if embedded_candidate
            else "first_page_heuristic"
            if heuristic_candidate
            else "ocr_unavailable"
            if not has_text_layer
            else "unresolved"
        )
        merged = _normalize_candidate(selected_candidate)

        if resolved_candidate:
            merged = _fill_missing_fields(merged, embedded_candidate)
            merged = _fill_missing_fields(merged, heuristic_candidate)
        elif embedded_candidate:
            merged = _fill_missing_fields(merged, heuristic_candidate)

        merged["source"] = _normalize_whitespace(display_name)
        merged["pdf_hash"] = pdf_hash
        merged["extraction_source"] = selected_strategy
        status = _determine_status(merged, had_error=bool(attempts and not resolved_candidate and selected_strategy == "unresolved"))

        error = None
        if status == "failed" and attempts:
            last_error = attempts[-1].get("error")
            error = str(last_error) if last_error else "Metadata extraction failed."

        return {
            "metadata": merged,
            "status": status,
            "selected_strategy": selected_strategy,
            "resolver_attempts": attempts,
            "error": error,
        }

    def detect_identifier_candidates(self, text: str) -> Dict[str, List[str]]:
        normalized_text = str(text or "")
        doi_matches = [_clean_doi(match.group(0)) for match in DOI_PATTERN.finditer(normalized_text)]
        isbn_matches = [_clean_isbn(match.group(0)) for match in ISBN_PATTERN.finditer(normalized_text)]
        pmid_matches: List[str] = []
        for match in PMID_PATTERN.finditer(normalized_text):
            pmid = _clean_pmid(match.group(1) or match.group(2))
            if pmid:
                pmid_matches.append(pmid)

        return {
            "doi": self._dedupe([value for value in doi_matches if value]),
            "isbn": self._dedupe([value for value in isbn_matches if value]),
            "pmid": self._dedupe([value for value in pmid_matches if value]),
        }

    def read_embedded_pdf_metadata(self, pdf_path: str) -> Dict[str, Any]:
        try:
            with fitz.open(pdf_path) as document:
                metadata = document.metadata or {}
        except Exception:
            return {}

        author_text = _normalize_whitespace(metadata.get("author"))
        creators = [_normalize_creator_name(part) for part in _split_author_names(author_text or "")]
        creators = [creator for creator in creators if creator]

        return _normalize_candidate(
            {
                "title": metadata.get("title"),
                "creators": creators,
                "year": metadata.get("creationDate") or metadata.get("modDate"),
                "publication_title": metadata.get("subject"),
                "language": metadata.get("language"),
            }
        )

    def build_first_page_metadata_candidate(self, first_page_text: str) -> Dict[str, Any]:
        lines = [line.strip() for line in (first_page_text or "").splitlines() if line.strip()]
        title = None
        creators: List[Dict[str, str]] = []
        year = None

        for line in lines[:12]:
            if not title and len(line.split()) >= 3 and not DOI_PATTERN.search(line):
                title = line
                continue
            if title and _looks_like_author_line(line):
                creators = [
                    creator
                    for creator in (_normalize_creator_name(part) for part in _split_author_names(line))
                    if creator
                ]
                if creators:
                    break

        joined = " ".join(lines[:25])
        year = _extract_year(joined)
        return _normalize_candidate(
            {
                "title": title,
                "creators": creators,
                "year": year,
            }
        )

    def resolve_identifier_metadata(
        self,
        *,
        identifier_candidates: Dict[str, List[str]],
        title_hint: Optional[str],
        attempts: List[Dict[str, Any]],
    ) -> Tuple[Dict[str, Any], Optional[str]]:
        for doi in identifier_candidates.get("doi") or []:
            candidate = self._resolve_crossref_doi(doi, attempts)
            if candidate:
                return candidate, "crossref_doi"

        for pmid in identifier_candidates.get("pmid") or []:
            candidate = self._resolve_pubmed_pmid(pmid, attempts)
            if candidate:
                return candidate, "pubmed_pmid"

        for isbn in identifier_candidates.get("isbn") or []:
            candidate = self._resolve_openlibrary_isbn(isbn, attempts)
            if candidate:
                return candidate, "openlibrary_isbn"

        if title_hint:
            candidate = self._search_crossref_by_title(title_hint, attempts)
            if candidate:
                return candidate, "crossref_query"

        return {}, None

    def _resolve_crossref_doi(self, doi: str, attempts: List[Dict[str, Any]]) -> Dict[str, Any]:
        url = f"https://api.crossref.org/works/{doi}"
        try:
            response = requests.get(url, headers=HTTP_HEADERS, timeout=HTTP_TIMEOUT_SECONDS)
            response.raise_for_status()
            payload = response.json()
            message = payload.get("message") if isinstance(payload, dict) else None
            if not isinstance(message, dict):
                attempts.append({"provider": "crossref", "strategy": "doi", "identifier": doi, "status": "invalid"})
                return {}
            attempts.append({"provider": "crossref", "strategy": "doi", "identifier": doi, "status": "success"})
            return _crossref_message_to_candidate(message)
        except Exception as exc:
            attempts.append({"provider": "crossref", "strategy": "doi", "identifier": doi, "status": "error", "error": str(exc)})
            return {}

    def _resolve_pubmed_pmid(self, pmid: str, attempts: List[Dict[str, Any]]) -> Dict[str, Any]:
        try:
            response = requests.get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                headers=HTTP_HEADERS,
                params={"db": "pubmed", "id": pmid, "retmode": "json"},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = response.json()
            candidate = _pubmed_to_candidate(payload, pmid)
            attempts.append(
                {
                    "provider": "pubmed",
                    "strategy": "pmid",
                    "identifier": pmid,
                    "status": "success" if candidate else "empty",
                }
            )
            return candidate
        except Exception as exc:
            attempts.append({"provider": "pubmed", "strategy": "pmid", "identifier": pmid, "status": "error", "error": str(exc)})
            return {}

    def _resolve_openlibrary_isbn(self, isbn: str, attempts: List[Dict[str, Any]]) -> Dict[str, Any]:
        try:
            response = requests.get(
                "https://openlibrary.org/api/books",
                headers=HTTP_HEADERS,
                params={"bibkeys": f"ISBN:{isbn}", "format": "json", "jscmd": "data"},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = response.json()
            candidate = _openlibrary_to_candidate(payload, isbn)
            attempts.append(
                {
                    "provider": "openlibrary",
                    "strategy": "isbn",
                    "identifier": isbn,
                    "status": "success" if candidate else "empty",
                }
            )
            return candidate
        except Exception as exc:
            attempts.append(
                {
                    "provider": "openlibrary",
                    "strategy": "isbn",
                    "identifier": isbn,
                    "status": "error",
                    "error": str(exc),
                }
            )
            return {}

    def _search_crossref_by_title(self, title: str, attempts: List[Dict[str, Any]]) -> Dict[str, Any]:
        try:
            response = requests.get(
                "https://api.crossref.org/works",
                headers=HTTP_HEADERS,
                params={"query.bibliographic": title, "rows": 1},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = response.json()
            items = ((payload.get("message") or {}).get("items") or []) if isinstance(payload, dict) else []
            first = items[0] if items else None
            candidate = _crossref_message_to_candidate(first) if isinstance(first, dict) else {}
            attempts.append(
                {
                    "provider": "crossref",
                    "strategy": "query",
                    "identifier": title,
                    "status": "success" if candidate else "empty",
                }
            )
            return candidate
        except Exception as exc:
            attempts.append(
                {
                    "provider": "crossref",
                    "strategy": "query",
                    "identifier": title,
                    "status": "error",
                    "error": str(exc),
                }
            )
            return {}

    def _extract_text_views(self, content: Dict[str, Any]) -> Tuple[str, str, str]:
        pages = content.get("pages") if isinstance(content, dict) else []
        if not isinstance(pages, list):
            return "", "", ""

        page_texts: List[str] = []
        first_page_lines: List[str] = []
        front_matter_pages: List[str] = []
        for index, page in enumerate(pages):
            if not isinstance(page, dict):
                continue
            blocks = page.get("blocks")
            if not isinstance(blocks, list):
                continue
            texts = [str(block.get("text") or "").strip() for block in blocks if isinstance(block, dict) and str(block.get("text") or "").strip()]
            if not texts:
                continue
            page_text = "\n".join(texts)
            page_texts.append(page_text)
            if index == 0:
                first_page_lines.extend(texts)
            if index < 3:
                front_matter_pages.append(page_text)

        return "\n\n".join(page_texts), "\n".join(first_page_lines), "\n\n".join(front_matter_pages)

    def _dedupe(self, values: List[str]) -> List[str]:
        seen = set()
        result: List[str] = []
        for value in values:
            if value in seen:
                continue
            seen.add(value)
            result.append(value)
        return result


source_metadata_extraction_service = SourceMetadataExtractionService()
