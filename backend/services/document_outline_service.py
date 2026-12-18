from __future__ import annotations

import logging
import re
from statistics import median
from typing import Any, Dict, List, Optional, Sequence, Set

from backend.core.errors import http_error
from backend.repositories.workspace_state import load_zotero_snapshot
from backend.services.highlight_store import load_sources_index
from backend.services.pdf_content import (
    load_outline_cache,
    save_outline_cache,
)
from backend.services.pdf_content_cache_service import pdf_content_cache_service


logger = logging.getLogger(__name__)
OUTLINE_CACHE_VERSION = 12
_CAPTION_RE = re.compile(
    r"^\s*(?:\[(?:table|figure)\]|table|figure|fig\.|appendix|supplementary|supplemental)\b",
    re.IGNORECASE,
)
_PAGE_MARKER_RE = re.compile(r"^\s*page\s*\d+(?:\s*of\s*\d+)?\s*$", re.IGNORECASE)
_PUBLICATION_META_RE = re.compile(
    r"(?:published:|citation in bibtex|manuscript submitted|open access support|conference sponsors|total citations|download|accepted|received|revised|copyright)",
    re.IGNORECASE,
)
_CONTACT_META_RE = re.compile(r"(?:@|https?://|www\.|doi:|doi\s)", re.IGNORECASE)
_AFFILIATION_RE = re.compile(
    r"(?:university|institute|department|school of|college|laboratory|centre|center|faculty|business school|research group|press|journal|conference|proceedings)",
    re.IGNORECASE,
)
_FRONT_MATTER_RE = re.compile(
    r"^(?:abstract|keywords|ccs concepts|additional key words|acm reference format|original research article|funding|funding details|disclosure statement|acknowledgements?|note|notes|orcid id|references)\b",
    re.IGNORECASE,
)
_SPECIAL_SECTION_RE = re.compile(
    r"^(?:abstract|keywords|ccs concepts|additional key words(?: and phrases)?|funding|funding details|disclosure statement|acknowledgements?|appendix|appendices|note|notes|references)\b",
    re.IGNORECASE,
)
_TABLE_FIELD_RE = re.compile(
    r"(?:\b(?:table|figure)\s+\d+\b|(?:^|\s)(?:term|criteria|code|role|name|definition|method|language)(?:\s+[A-Z][A-Za-z]+){0,2}\s*$)",
    re.IGNORECASE,
)
_NUMBERED_OUTLINE_RE = re.compile(r"^\s*((?:\d+(?:\.\d+)*))\s+(.+)$")
_EMBEDDED_NUMBERED_OUTLINE_RE = re.compile(
    r"(?:^|[\.:\n]\s+)\s*((?:\d+(?:\.\d+)*))\s+([A-Z][A-Za-z0-9'’\"”“\-(),:/& ]{2,140})\s*$"
)
_INLINE_NUMBERED_HEADING_RE = re.compile(
    r"(?:(?<=^)|(?<=[\.\:\;\)])\s+)\s*((?:[1-9]\d?(?:\.\d+){0,3}))\s+(.+)$"
)
_NUMBERED_SEGMENT_START_RE = re.compile(r"(?=(?:^|\s)((?:[1-9]\d?(?:\.\d+){0,3}))\s+[A-Z])")
_AUTHOR_HEADER_RE = re.compile(r"^[A-Z][A-Za-z'’\-]+ et al\.?\s+\d+$", re.IGNORECASE)
_ARXIV_RE = re.compile(r"\barxiv:\s*\d{4}\.\d{4,5}", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[\w.\-+]+@[\w.\-]+\.[A-Za-z]{2,}")
_YEAR_PREFIX_RE = re.compile(r"^(?:19|20)\d{2}$")
_NUMBER_CLUSTER_RE = re.compile(r"^(?:\d+\s*[,;\]]\s*){2,}\d+\b")
_DATE_HEADING_RE = re.compile(
    r"^\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\b",
    re.IGNORECASE,
)
_PRINTED_TOC_HEADING_RE = re.compile(r"^(?:contents|table of contents)$", re.IGNORECASE)
_PRINTED_TOC_LINE_RE = re.compile(
    r"^\s*(?:(?:[A-Z](?:\.[0-9]+)?)|(?:\d+(?:\.\d+){0,3}))?\s*([A-Za-z].*?)\s+(\d{1,3})\s*$"
)
_VERSION_META_RE = re.compile(
    r"\b(?:version|draft|preprint|working paper|revision|revised|updated|submitted)\b",
    re.IGNORECASE,
)
_MONTH_YEAR_RE = re.compile(
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june|july|august|september|october|november|december)\b.*\b(?:19|20)\d{2}\b",
    re.IGNORECASE,
)
_ALL_CAPS_TOKEN_RE = re.compile(r"^[A-Z0-9][A-Z0-9'’&/\-]*$")
_TITLE_TOKEN_RE = re.compile(r"^[A-Z][A-Za-z0-9'’&/\-]*$")
_LOWER_CONNECTORS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "by",
    "for",
    "from",
    "in",
    "into",
    "of",
    "on",
    "or",
    "the",
    "to",
    "via",
    "with",
    "what",
    "when",
    "where",
    "who",
    "why",
    "how",
}


def _normalize_text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _normalize_pdf_hash(value: Any) -> str:
    return str(value or "").strip()


def _normalize_collection_key(value: Any) -> str:
    return str(value or "").strip()


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _is_heading_like(text: str) -> bool:
    normalized = _normalize_text(text)
    if not normalized or len(normalized) > 120:
        return False
    if normalized.endswith("."):
        return False
    if _DATE_HEADING_RE.match(normalized):
        return False
    words = normalized.split()
    if len(words) > 10:
        return False
    alpha_ratio = sum(1 for char in normalized if char.isalpha()) / max(len(normalized), 1)
    if alpha_ratio < 0.5:
        return False
    if _CAPTION_RE.match(normalized):
        return False
    if _PAGE_MARKER_RE.match(normalized):
        return False
    if _PUBLICATION_META_RE.search(normalized):
        return False
    if _CONTACT_META_RE.search(normalized):
        return False
    if normalized.count(",") > 1 or ";" in normalized:
        return False
    title_score = sum(1 for word in words if word[:1].isupper() or word.isupper() or word[:1].isdigit())
    return title_score >= max(1, len(words) // 2)


def _is_valid_section_prefix(prefix: str) -> bool:
    normalized = _normalize_text(prefix).rstrip(".")
    if not normalized:
        return False
    if _YEAR_PREFIX_RE.match(normalized):
        return False
    parts = normalized.split(".")
    if not all(part.isdigit() for part in parts):
        return False
    if len(parts) > 4:
        return False
    values = [int(part) for part in parts]
    if any(value <= 0 or value >= 100 for value in values):
        return False
    return True


def _heading_depth_from_prefix(prefix: str) -> int:
    normalized = _normalize_text(prefix).rstrip(".")
    return min(normalized.count(".") + 1, 4)


def _truncate_heading_rest(rest: str, *, aggressive: bool) -> str:
    normalized = _normalize_text(rest)
    if not normalized:
        return ""
    if normalized.endswith("."):
        normalized = normalized[:-1].strip()

    sentence_split = re.split(r"(?<=[\.\!\?])\s+", normalized, maxsplit=1)
    if sentence_split:
        first_sentence = _normalize_text(sentence_split[0]).rstrip(".")
        if 1 <= len(first_sentence.split()) <= 16 and len(first_sentence) <= 160:
            normalized = first_sentence

    if not aggressive:
        tokens = []
        for raw_token in normalized.split():
            cleaned = raw_token.strip("()[]{}\"'`,;")
            if not cleaned:
                continue
            if "[" in raw_token or "]" in raw_token:
                break
            if _EMAIL_RE.search(cleaned) or _CONTACT_META_RE.search(cleaned):
                break
            tokens.append(raw_token.rstrip(",;"))
            if len(tokens) >= 12:
                break
        return _normalize_text(" ".join(tokens)).rstrip(".:")

    tokens = normalized.split()
    if not tokens:
        return ""

    collected: List[str] = []
    uppercase_mode = True
    seen_content = False

    for token in tokens:
        cleaned = token.strip("()[]{}\"'`,;")
        lower = cleaned.casefold()
        if not cleaned:
            continue
        if "[" in token or "]" in token:
            break
        if _EMAIL_RE.search(cleaned) or _CONTACT_META_RE.search(cleaned):
            break
        is_connector = lower in _LOWER_CONNECTORS
        is_all_caps = bool(_ALL_CAPS_TOKEN_RE.match(cleaned))
        is_title = bool(_TITLE_TOKEN_RE.match(cleaned))

        if uppercase_mode:
            if collected and seen_content and is_title and not is_all_caps and not is_connector:
                break
            if not (is_all_caps or is_connector or cleaned[:1].isdigit()):
                uppercase_mode = False

        if not uppercase_mode and collected and not (is_title or is_connector or cleaned[:1].isdigit()):
            break

        collected.append(token.rstrip(",;"))
        seen_content = seen_content or not is_connector

        if cleaned.endswith(":") and len(collected) >= 2:
            uppercase_mode = False
        if len(collected) >= 14:
            break

    label = _normalize_text(" ".join(collected)).rstrip(".")
    return label if len(label) <= 160 else _normalize_text(" ".join(collected[:12])).rstrip(".")


def _is_heading_phrase(label: str) -> bool:
    normalized = _normalize_text(label)
    if not normalized or len(normalized) > 160:
        return False
    if _NUMBER_CLUSTER_RE.match(normalized):
        return False
    if _DATE_HEADING_RE.match(normalized):
        return False
    words = normalized.split()
    if not words or len(words) > 14:
        return False
    alpha_words = [word for word in words if any(char.isalpha() for char in word)]
    if not alpha_words:
        return False
    digit_words = [word for word in words if word.isdigit()]
    if digit_words and len(digit_words) > max(1, len(words) // 4):
        return False
    if any(_EMAIL_RE.search(word) for word in words):
        return False
    first_lower = alpha_words[0].strip("()[]{}\"'`,;").casefold()
    if first_lower in {"we", "i", "they", "he", "she", "it", "this", "these", "those"}:
        return False
    if len(words) == 1 and len(alpha_words[0]) < 4:
        return False
    titleish = sum(
        1
        for word in words
        if _ALL_CAPS_TOKEN_RE.match(word.strip("()[]{}\"'`,;"))
        or _TITLE_TOKEN_RE.match(word.strip("()[]{}\"'`,;"))
        or word.strip("()[]{}\"'`,;").casefold() in _LOWER_CONNECTORS
    )
    return titleish >= max(1, len(words) // 2)


def _is_sentence_case_heading(label: str) -> bool:
    normalized = _normalize_text(label)
    if not normalized or len(normalized) > 160:
        return False
    if normalized.endswith("."):
        return False
    if _NUMBER_CLUSTER_RE.match(normalized):
        return False
    if _DATE_HEADING_RE.match(normalized):
        return False
    if _CONTACT_META_RE.search(normalized) or _EMAIL_RE.search(normalized):
        return False

    words = normalized.split()
    if not 2 <= len(words) <= 12:
        return False
    alpha_words = [word for word in words if any(char.isalpha() for char in word)]
    if len(alpha_words) < 2:
        return False
    first = alpha_words[0].strip("()[]{}\"'`,;")
    if not first[:1].isupper():
        return False
    if first.casefold() in {"we", "i", "they", "he", "she", "it", "this", "these", "those"}:
        return False
    lower_sentence_words = [
        word for word in alpha_words[1:] if word[:1].islower() and word.casefold() not in _LOWER_CONNECTORS
    ]
    return len(lower_sentence_words) <= max(3, len(alpha_words) - 1)


def _is_special_section_heading(text: str) -> bool:
    normalized = _normalize_text(text)
    if not normalized:
        return False
    stripped = _strip_numeric_prefix(normalized)
    if not _SPECIAL_SECTION_RE.match(stripped):
        return False
    return len(stripped.split()) <= 6


def _looks_like_person_name_line(text: str) -> bool:
    normalized = _normalize_text(text)
    if not normalized:
        return False
    if any(char.isdigit() for char in normalized):
        return False
    if any(marker in normalized for marker in (":", ";", "@", "http", "www.")):
        return False
    words = [word.strip("()[]{}\"'`,.") for word in normalized.split() if word.strip("()[]{}\"'`,.")]
    if not 2 <= len(words) <= 5:
        return False

    allowed_lower = {"de", "del", "der", "di", "la", "le", "van", "von", "da", "dos"}
    capitalized = 0
    for word in words:
        lower = word.casefold()
        if lower in allowed_lower:
            continue
        if len(word) == 1 and word.isupper():
            capitalized += 1
            continue
        if word[:1].isupper() and any(char.isalpha() for char in word[1:]):
            capitalized += 1
            continue
        return False
    return capitalized >= max(2, len(words) - 1)


def _looks_like_title_page_meta(text: str) -> bool:
    normalized = _normalize_text(text)
    if not normalized:
        return False
    if _VERSION_META_RE.search(normalized):
        return True
    if _MONTH_YEAR_RE.search(normalized) and len(normalized.split()) <= 8:
        return True
    if "substantially revised version" in normalized.casefold():
        return True
    return False


def _has_title_page_anchor(
    page_blocks: Sequence[Dict[str, Any]],
    *,
    body_font_size: float,
    page_height: Optional[float],
) -> bool:
    if not page_blocks:
        return False

    for block in page_blocks[:4]:
        text = _normalize_text(block.get("text"))
        if not text or len(text) < 24:
            continue
        font_size = _safe_float(block.get("font_size"), body_font_size) or body_font_size
        y_position = _safe_float(block.get("y_position"))
        if page_height and y_position is not None and y_position > page_height * 0.2:
            continue
        if font_size >= body_font_size + 3.0 and (bool(block.get("is_bold")) or str(block.get("type") or "").lower() == "title"):
            return True
    return False


def _extract_numbered_heading_candidate(text: str) -> Optional[Dict[str, Any]]:
    normalized = _normalize_text(text)
    if not normalized:
        return None
    if _ARXIV_RE.search(normalized) or _PUBLICATION_META_RE.search(normalized):
        return None
    if _NUMBER_CLUSTER_RE.match(normalized):
        return None

    patterns = (
        (_NUMBERED_OUTLINE_RE.match(normalized), False),
        (_INLINE_NUMBERED_HEADING_RE.search(normalized), True),
    )
    for match, aggressive in patterns:
        if not match:
            continue
        prefix = _normalize_text(match.group(1)).rstrip(".")
        if not _is_valid_section_prefix(prefix):
            continue
        label_rest = _truncate_heading_rest(match.group(2), aggressive=aggressive)
        if not label_rest:
            continue
        if aggressive:
            if not _is_heading_phrase(label_rest):
                continue
        elif not (_is_heading_phrase(label_rest) or _is_sentence_case_heading(label_rest)):
            continue
        if _looks_like_noise_block(
            f"{prefix} {label_rest}",
            block_type="subtitle",
            y_position=None,
            page_height=None,
            is_bold=False,
            repeated_count=0,
        ):
            continue
        return {
            "label": f"{prefix} {label_rest}".rstrip("."),
            "level": _heading_depth_from_prefix(prefix),
        }
    return None


def _extract_numbered_heading_segments(text: str) -> List[Dict[str, Any]]:
    normalized = _normalize_text(text)
    if not normalized:
        return []

    matches = list(_NUMBERED_SEGMENT_START_RE.finditer(normalized))
    if not matches:
        candidate = _extract_numbered_heading_candidate(normalized)
        return [candidate] if candidate else []

    segments: List[Dict[str, Any]] = []
    for index, match in enumerate(matches):
        start = match.start(1)
        end = matches[index + 1].start(1) if index + 1 < len(matches) else len(normalized)
        segment_text = _normalize_text(normalized[start:end])
        candidate = _extract_numbered_heading_candidate(segment_text)
        if candidate:
            segments.append(candidate)
    return segments


def _canonical_repeat_key(text: str) -> str:
    normalized = _normalize_text(text).casefold()
    if not normalized:
        return ""
    normalized = re.sub(r"\bpage\s+\d+(?:\s+of\s+\d+)?\b", "", normalized)
    normalized = re.sub(r"\b\d+:\d+\b", "", normalized)
    normalized = re.sub(r"^\d+\s+", "", normalized)
    normalized = re.sub(r"\s+\d+$", "", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip(" -,:;.")
    return normalized


def _strip_numeric_prefix(text: str) -> str:
    normalized = _normalize_text(text)
    return _normalize_text(re.sub(r"^\s*(?:\d+(?:\.\d+){0,3})\s+", "", normalized))


def _normalize_heading_key(text: str) -> str:
    normalized = _strip_numeric_prefix(text).casefold()
    normalized = normalized.replace("&", " and ")
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    return " ".join(normalized.split()).strip()


def _is_table_like_cluster(
    page_blocks: Sequence[Dict[str, Any]],
    block_index: int,
    *,
    body_font_size: float,
) -> bool:
    current = page_blocks[block_index]
    current_text = _normalize_text(current.get("text"))
    current_y = _safe_float(current.get("y_position"))
    current_font = _safe_float(current.get("font_size"), body_font_size) or body_font_size
    current_x = _safe_float(current.get("x_position"))
    if not current_text or current_y is None:
        return False

    neighbors = 0
    for other_index, other in enumerate(page_blocks):
        if other_index == block_index:
            continue
        other_text = _normalize_text(other.get("text"))
        other_y = _safe_float(other.get("y_position"))
        other_font = _safe_float(other.get("font_size"), body_font_size) or body_font_size
        other_x = _safe_float(other.get("x_position"))
        if not other_text or other_y is None:
            continue
        if abs(other_y - current_y) > 120:
            continue
        if abs(other_font - current_font) > 1.0:
            continue
        if current_x is not None and other_x is not None and abs(other_x - current_x) > 220:
            continue
        if len(other_text) > 60:
            continue
        neighbors += 1
        if neighbors >= 3:
            return True
    return False


def _looks_like_noise_block(
    text: str,
    *,
    block_type: str,
    y_position: Optional[float],
    page_height: Optional[float],
    is_bold: bool,
    repeated_count: int,
) -> bool:
    normalized = _normalize_text(text)
    if not normalized:
        return True

    lower = normalized.casefold()
    top_zone = bool(page_height and y_position is not None and y_position < page_height * 0.25)
    bottom_zone = bool(page_height and y_position is not None and y_position > page_height * 0.8)
    short = len(normalized) <= 120

    if _CAPTION_RE.match(normalized):
        return True
    if _FRONT_MATTER_RE.match(normalized) and not _is_special_section_heading(normalized):
        return True
    if _TABLE_FIELD_RE.search(normalized) and block_type == "paragraph":
        return True
    if _PAGE_MARKER_RE.match(normalized):
        return True
    if _PUBLICATION_META_RE.search(normalized):
        return True
    if _CONTACT_META_RE.search(normalized):
        return True
    if _ARXIV_RE.search(normalized):
        return True
    if _AUTHOR_HEADER_RE.match(normalized):
        return True
    if _EMAIL_RE.search(normalized):
        return True
    if re.search(r"\b\d+:\d+\b", normalized):
        return True
    if _NUMBER_CLUSTER_RE.match(normalized):
        return True

    if any(marker in lower for marker in ("copyright", "manuscript", "conference sponsors", "open access support")):
        return True

    if (top_zone or bottom_zone) and not is_bold and _AFFILIATION_RE.search(normalized):
        return True

    if top_zone and repeated_count >= 3 and short and block_type != "title":
        if any(marker in lower for marker in ("journal", "conference", "proceedings", "page ", "vol.", "no.")):
            return True

    if bottom_zone and repeated_count >= 2 and short and block_type != "title":
        if any(marker in lower for marker in ("journal", "conference", "page ", "vol.", "no.")):
            return True

    if block_type == "paragraph":
        if _is_special_section_heading(normalized):
            return False
        if len(normalized.split()) > 10:
            return True
        if "," in normalized and _AFFILIATION_RE.search(normalized):
            return True
        if _CONTACT_META_RE.search(normalized) or "et al" in lower:
            return True

    return False


class DocumentOutlineService:
    def __init__(self) -> None:
        self._source_index_by_hash: Dict[str, Dict[str, Any]] = {}

    def _get_or_build_document_outline(
        self,
        normalized_hash: str,
        *,
        content: Optional[Dict[str, Any]] = None,
        source_label: Optional[str] = None,
    ) -> Dict[str, Any]:
        cached = load_outline_cache(normalized_hash)
        if cached is not None and _safe_int(cached.get("outline_version"), 0) >= OUTLINE_CACHE_VERSION:
            return cached

        source_content = content
        if not isinstance(source_content, dict):
            source_content = pdf_content_cache_service.get_or_build_content(normalized_hash).content
        if not isinstance(source_content, dict):
            raise http_error(500, "OUTLINE_CONTENT_INVALID", "No se pudo construir el contenido del outline.")

        outline = self.build_document_outline(
            pdf_hash=normalized_hash,
            content=source_content,
            source_label=source_label or self._resolve_source_label(normalized_hash),
            scope_type="document",
            scope_key=normalized_hash,
        )
        save_outline_cache(normalized_hash, outline)
        return outline

    def _find_toc_block_match(
        self,
        title: str,
        page_blocks: Sequence[Dict[str, Any]],
        *,
        body_font_size: float,
    ) -> Optional[str]:
        target_key = _normalize_heading_key(title)
        if not target_key:
            return None

        best_label: Optional[str] = None
        best_score = 0.0

        for block in page_blocks:
            text = _normalize_text(block.get("text"))
            if not text:
                continue
            block_type = str(block.get("type") or "paragraph").strip().lower()
            font_size = _safe_float(block.get("font_size"), body_font_size) or body_font_size
            if _looks_like_noise_block(
                text,
                block_type=block_type,
                y_position=_safe_float(block.get("y_position")),
                page_height=_safe_float(block.get("page_height")),
                is_bold=bool(block.get("is_bold")),
                repeated_count=0,
            ):
                continue

            segment_candidates = _extract_numbered_heading_segments(text)
            for segment_candidate in segment_candidates:
                candidate_label = segment_candidate["label"]
                candidate_key = _normalize_heading_key(candidate_label)
                if not candidate_key:
                    continue
                score = 0.0
                if candidate_key == target_key:
                    score += 7.0
                elif candidate_key.startswith(target_key) or target_key.startswith(candidate_key):
                    score += 5.5
                elif target_key in candidate_key:
                    score += 4.0
                else:
                    continue
                score += 2.0
                if block_type in {"title", "subtitle"}:
                    score += 1.0
                if font_size >= body_font_size + 0.5:
                    score += 0.5
                if score > best_score:
                    best_score = score
                    best_label = candidate_label

            raw_candidate_key = _normalize_heading_key(text)
            candidate_label = text
            numbered_candidate = None

            if raw_candidate_key == target_key or raw_candidate_key.startswith(target_key):
                candidate_label = text
            else:
                numbered_candidate = _extract_numbered_heading_candidate(text)
                if numbered_candidate:
                    candidate_label = numbered_candidate["label"]
                elif block_type not in {"title", "subtitle", "list_item"} and not _is_heading_like(text):
                    continue

            candidate_key = _normalize_heading_key(candidate_label)
            if not candidate_key:
                continue

            score = 0.0
            if candidate_key == target_key:
                score += 6.0
            elif candidate_key.startswith(target_key) or target_key.startswith(candidate_key):
                score += 4.5
            elif target_key in candidate_key:
                score += 3.5
            else:
                continue

            if numbered_candidate:
                score += 2.0
            if block_type in {"title", "subtitle"}:
                score += 1.0
            if font_size >= body_font_size + 1.0:
                score += 0.5
            if len(candidate_label) <= len(title) + 24:
                score += 0.5

            if score > best_score:
                best_score = score
                best_label = candidate_label

        return best_label if best_score >= 4.5 else None

    def _extract_printed_toc_entries(self, pages: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        candidate_pages: List[Sequence[Dict[str, Any]]] = []
        for page in pages[:6]:
            blocks = page.get("blocks") if isinstance(page.get("blocks"), list) else []
            if any(_PRINTED_TOC_HEADING_RE.match(_normalize_text(block.get("text"))) for block in blocks):
                candidate_pages.append(blocks)

        if not candidate_pages:
            return []

        entries: List[Dict[str, Any]] = []
        for blocks in candidate_pages:
            for block in blocks:
                text = _normalize_text(block.get("text"))
                if not text or _PRINTED_TOC_HEADING_RE.match(text):
                    continue
                match = _PRINTED_TOC_LINE_RE.match(text)
                if not match:
                    continue
                title = _normalize_text(match.group(1))
                page_number = _safe_int(match.group(2), 0)
                if not title or page_number <= 0:
                    continue
                numbered = _extract_numbered_heading_candidate(title)
                if numbered:
                    entries.append(
                        {
                            "title": numbered["label"],
                            "level": numbered["level"],
                            "page_number": page_number,
                        }
                    )
                    continue
                if _is_heading_like(title) or _is_special_section_heading(title):
                    entries.append(
                        {
                            "title": title,
                            "level": 1,
                            "page_number": page_number,
                        }
                    )

        deduped: List[Dict[str, Any]] = []
        seen: Set[tuple[int, str]] = set()
        for entry in entries:
            key = (entry["page_number"], entry["title"].casefold())
            if key in seen:
                continue
            seen.add(key)
            deduped.append(entry)
        return deduped

    def _build_outline_from_toc(
        self,
        *,
        toc_entries: Sequence[Dict[str, Any]],
        pages: Sequence[Dict[str, Any]],
        pdf_hash: str,
        source_label: str,
    ) -> List[Dict[str, Any]]:
        body_font_sizes: List[float] = []
        page_blocks_by_number: Dict[int, Sequence[Dict[str, Any]]] = {}
        for page in pages:
            page_number = _safe_int(page.get("page_number"), 0)
            blocks = page.get("blocks") if isinstance(page.get("blocks"), list) else []
            page_blocks_by_number[page_number] = blocks
            for block in blocks:
                font_size = _safe_float(block.get("font_size"))
                if font_size and 5 <= font_size <= 48:
                    body_font_sizes.append(font_size)

        body_font_size = median(body_font_sizes) if body_font_sizes else 10.0
        items: List[Dict[str, Any]] = []
        seen: Set[tuple[int, int, str]] = set()

        for entry in toc_entries:
            title = _normalize_text(entry.get("title"))
            page_number = _safe_int(entry.get("page_number"), 0)
            level = max(1, _safe_int(entry.get("level"), 1))
            if not title or page_number <= 0:
                continue

            matched_label = self._find_toc_block_match(
                title,
                page_blocks_by_number.get(page_number, []),
                body_font_size=body_font_size,
            )
            label = matched_label or title
            matched_key = _normalize_heading_key(matched_label or "")
            title_key = _normalize_heading_key(title)
            if matched_label and matched_key and title_key != matched_key and title_key.startswith(matched_key):
                if len(title_key.split()) >= len(matched_key.split()) + 2:
                    label = title
            dedupe_key = (page_number, level, label.casefold())
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            items.append(
                {
                    "label": label,
                    "level": level,
                    "page_number": page_number,
                    "document_pdf_hash": pdf_hash,
                    "source_label": source_label,
                    "confidence": 0.98 if matched_label else 0.94,
                    "approximate": matched_label is None or label != (matched_label or title),
                }
            )

        return self._repair_outline_hierarchy(items)

    def _repair_outline_hierarchy(self, items: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        repaired: List[Dict[str, Any]] = []
        last_level = 0

        for raw_item in items:
            item = dict(raw_item)
            label = _normalize_text(item.get("label"))
            if not label:
                continue

            numbered = _extract_numbered_heading_candidate(label)
            if numbered:
                item["label"] = numbered["label"]
                item["level"] = numbered["level"]

            level = max(1, _safe_int(item.get("level"), 1))
            if repaired and level > last_level + 1:
                item["level"] = last_level + 1
                item["approximate"] = True
                level = item["level"]

            dedupe_key = (
                _safe_int(item.get("page_number"), 0),
                _safe_int(item.get("level"), 1),
                _normalize_text(item.get("label")).casefold(),
            )
            if repaired:
                prev = repaired[-1]
                prev_key = (
                    _safe_int(prev.get("page_number"), 0),
                    _safe_int(prev.get("level"), 1),
                    _normalize_text(prev.get("label")).casefold(),
                )
                if dedupe_key == prev_key:
                    continue

            repaired.append(item)
            last_level = max(1, _safe_int(item.get("level"), 1))

        return repaired

    def get_document_outline_response(self, source_hash: str) -> Dict[str, Any]:
        normalized_hash = _normalize_pdf_hash(source_hash)
        if not normalized_hash:
            raise http_error(400, "INVALID_SOURCE_HASH", "source_hash is required.")
        return self._get_or_build_document_outline(normalized_hash)

    def get_zotero_collection_outline_response(self, collection_key: str) -> Dict[str, Any]:
        normalized_key = _normalize_collection_key(collection_key)
        if not normalized_key:
            raise http_error(400, "INVALID_COLLECTION_KEY", "collection_key is required.")

        snapshot = load_zotero_snapshot()
        collection = self._find_collection(snapshot, normalized_key)
        if not collection:
            raise http_error(404, "COLLECTION_NOT_FOUND", f"Collection not found: {normalized_key}")

        descendant_keys = self._collect_descendant_collection_keys(snapshot, normalized_key)
        document_entries = self._collect_collection_documents(snapshot, descendant_keys)
        outline_items: List[Dict[str, Any]] = []
        source_document_count = 0
        approximate = False

        for entry in document_entries:
            pdf_hash = _normalize_pdf_hash(entry.get("pdf_hash"))
            if not pdf_hash:
                continue
            source_document_count += 1
            try:
                outline = self.get_document_outline_response(pdf_hash)
            except Exception as exc:
                logger.warning(
                    "[DocumentOutline] Could not build outline for %s in collection %s: %s",
                    pdf_hash,
                    normalized_key,
                    exc,
                )
                approximate = True
                continue

            approximate = approximate or bool(outline.get("approximate"))
            outline_items.extend(self._attach_collection_context(outline.get("items") or [], entry))

        return {
            "scope_type": "folder",
            "scope_key": normalized_key,
            "scope_label": str(collection.get("name") or "Untitled collection"),
            "approximate": bool(approximate or any(item.get("approximate") for item in outline_items)),
            "source_document_count": source_document_count,
            "items": outline_items,
        }

    def prime_document_outline(
        self,
        pdf_hash: str,
        content: Optional[Dict[str, Any]] = None,
        source_label: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        normalized_hash = _normalize_pdf_hash(pdf_hash)
        if not normalized_hash:
            return None
        try:
            return self._get_or_build_document_outline(
                normalized_hash,
                content=content,
                source_label=source_label,
            )
        except Exception as exc:
            logger.warning(
                "[DocumentOutline] No se pudo preparar outline para %s: %s",
                normalized_hash[:8],
                exc,
            )
            return None

    def build_document_outline(
        self,
        *,
        pdf_hash: str,
        content: Dict[str, Any],
        source_label: str,
        scope_type: str,
        scope_key: str,
    ) -> Dict[str, Any]:
        pages = content.get("pages") if isinstance(content.get("pages"), list) else []
        toc_entries = content.get("toc") if isinstance(content.get("toc"), list) else []
        if not toc_entries:
            toc_entries = self._extract_printed_toc_entries(pages)
        if toc_entries:
            toc_items = self._build_outline_from_toc(
                toc_entries=toc_entries,
                pages=pages,
                pdf_hash=pdf_hash,
                source_label=source_label,
            )
            if toc_items:
                return {
                    "outline_version": OUTLINE_CACHE_VERSION,
                    "scope_type": scope_type,
                    "scope_key": scope_key,
                    "scope_label": source_label,
                    "approximate": any(item.get("approximate") for item in toc_items),
                    "source_document_count": None if scope_type == "document" else 1,
                    "items": toc_items,
                }

        items: List[Dict[str, Any]] = []
        text_pages: Dict[str, Set[int]] = {}
        canonical_pages: Dict[str, Set[int]] = {}
        document_font_sizes: List[float] = []

        for page_data in pages:
            page_number = _safe_int(page_data.get("page_number"), 0)
            page_blocks = page_data.get("blocks") if isinstance(page_data.get("blocks"), list) else []
            for block in page_blocks:
                text = _normalize_text(block.get("text"))
                if not text:
                    continue
                normalized_text = text.casefold()
                text_pages.setdefault(normalized_text, set()).add(page_number)
                canonical_key = _canonical_repeat_key(text)
                if canonical_key:
                    canonical_pages.setdefault(canonical_key, set()).add(page_number)
                font_size = _safe_float(block.get("font_size"))
                if font_size and 5 <= font_size <= 48:
                    document_font_sizes.append(font_size)

        body_font_size = median(document_font_sizes) if document_font_sizes else 10.0
        document_title_seen = False

        last_emitted: Optional[str] = None
        for page_data in pages:
            page_number = _safe_int(page_data.get("page_number"), 0)
            page_blocks = page_data.get("blocks") if isinstance(page_data.get("blocks"), list) else []
            for block_index, block in enumerate(page_blocks):
                outline_item = self._build_outline_item(
                    block=block,
                    block_index=block_index,
                    page_blocks=page_blocks,
                    page_number=page_number,
                    pdf_hash=pdf_hash,
                    source_label=source_label,
                    repeated_pages=text_pages,
                    repeated_canonical_pages=canonical_pages,
                    body_font_size=body_font_size,
                    has_document_title=document_title_seen,
                )
                if not outline_item:
                    continue
                if outline_item["label"].casefold() == (last_emitted or "").casefold():
                    continue
                if outline_item["level"] == 1 and not document_title_seen and outline_item["page_number"] == 1:
                    document_title_seen = True
                last_emitted = outline_item["label"]
                items.append(outline_item)

        items = self._repair_outline_hierarchy(items)

        approximate = bool(items) and any(item.get("approximate") for item in items)
        if not items:
            approximate = False

        return {
            "outline_version": OUTLINE_CACHE_VERSION,
            "scope_type": scope_type,
            "scope_key": scope_key,
            "scope_label": source_label,
            "approximate": approximate,
            "source_document_count": None if scope_type == "document" else 1,
            "items": items,
        }

    def _build_outline_item(
        self,
        *,
        block: Dict[str, Any],
        block_index: int,
        page_blocks: Sequence[Dict[str, Any]],
        page_number: int,
        pdf_hash: str,
        source_label: str,
        repeated_pages: Dict[str, Set[int]],
        repeated_canonical_pages: Dict[str, Set[int]],
        body_font_size: float,
        has_document_title: bool,
    ) -> Optional[Dict[str, Any]]:
        text = _normalize_text(block.get("text"))
        if not text:
            return None

        block_type = str(block.get("type") or "paragraph").strip().lower()
        region_type = str(block.get("region_type") or "body").strip().lower()

        confidence = block.get("confidence")
        try:
            confidence_value = float(confidence)
        except (TypeError, ValueError):
            confidence_value = 0.35

        approximate = bool(block.get("approximate", False))
        level = _safe_int(block.get("level"), 0) or None
        y_position = block.get("y_position")
        x_position = _safe_float(block.get("x_position"))
        width = _safe_float(block.get("width"))
        height = _safe_float(block.get("height"))
        page_width = _safe_float(block.get("page_width"))
        page_height = _safe_float(block.get("page_height"))
        font_size = _safe_float(block.get("font_size"), body_font_size) or body_font_size
        try:
            y_position_value = float(y_position)
        except (TypeError, ValueError):
            y_position_value = None

        repeated_count = len(repeated_pages.get(text.casefold(), set()))
        canonical_repeat_count = len(repeated_canonical_pages.get(_canonical_repeat_key(text), set()))

        prev_block = page_blocks[block_index - 1] if block_index > 0 else None
        next_block = page_blocks[block_index + 1] if block_index + 1 < len(page_blocks) else None
        prev_y = _safe_float(prev_block.get("y_position")) if prev_block else None
        prev_height = _safe_float(prev_block.get("height")) if prev_block else None
        next_y = _safe_float(next_block.get("y_position")) if next_block else None
        gap_before = (
            max(0.0, (y_position_value or 0.0) - (prev_y or 0.0) - (prev_height or 0.0))
            if prev_block and prev_y is not None and prev_height is not None and y_position_value is not None
            else None
        )
        gap_after = (
            max(0.0, (next_y or 0.0) - (y_position_value or 0.0) - (height or 0.0))
            if next_block and next_y is not None and y_position_value is not None and height is not None
            else None
        )
        width_ratio = (width / page_width) if width and page_width else None
        centered = bool(
            page_width
            and x_position is not None
            and width is not None
            and abs((x_position + width / 2) - (page_width / 2)) <= page_width * 0.12
        )
        title_page_anchor = _has_title_page_anchor(
            page_blocks,
            body_font_size=body_font_size,
            page_height=page_height,
        )

        numbered_outline = None
        if block_type in {"title", "subtitle", "list_item"}:
            direct_numbered = _NUMBERED_OUTLINE_RE.match(text)
            if direct_numbered and _is_valid_section_prefix(direct_numbered.group(1)):
                full_rest = _normalize_text(direct_numbered.group(2)).rstrip(".")
                if len(text) <= 120 and _is_heading_phrase(full_rest):
                    numbered_outline = {
                        "label": f"{_normalize_text(direct_numbered.group(1)).rstrip('.')} {full_rest}",
                        "level": _heading_depth_from_prefix(direct_numbered.group(1)),
                    }
        if not numbered_outline:
            numbered_outline = _extract_numbered_heading_candidate(text)
        if numbered_outline:
            block_type = "subtitle" if numbered_outline["level"] > 1 else "title"
            level = numbered_outline["level"]
            text = numbered_outline["label"]
            confidence_value = max(confidence_value, 0.9 if level == 1 else 0.86)
            approximate = approximate or gap_before is None or gap_before < font_size * 0.4

        section_like = bool(numbered_outline)
        normalized_lower = text.casefold()

        if _looks_like_noise_block(
            text,
            block_type=block_type,
            y_position=y_position_value,
            page_height=page_height,
            is_bold=bool(block.get("is_bold")),
            repeated_count=max(repeated_count, canonical_repeat_count),
        ):
            return None
        if region_type in {"table_like", "figure_like"} and not section_like:
            return None

        if canonical_repeat_count >= 2 and page_number > 1 and y_position_value is not None and page_height:
            if y_position_value < page_height * 0.18 or y_position_value > page_height * 0.82:
                return None

        if _DATE_HEADING_RE.match(text):
            return None
        if page_number == 1 and not section_like and not _is_special_section_heading(text):
            if _looks_like_title_page_meta(text):
                return None
            if (
                (has_document_title or title_page_anchor)
                and y_position_value is not None
                and page_height
                and y_position_value < page_height * 0.34
            ):
                if _looks_like_person_name_line(text):
                    return None
                if font_size <= body_font_size + 1.6 and len(text.split()) <= 8:
                    return None
        if _is_special_section_heading(text):
            block_type = "title"
            level = 1
            confidence_value = max(confidence_value, 0.78)
            approximate = approximate or not bool(block.get("is_bold"))
        if _AUTHOR_HEADER_RE.match(text):
            return None
        if font_size <= max(5.0, body_font_size - 2.5) and not section_like:
            return None

        if section_like:
            if canonical_repeat_count >= 2 and page_number > 1 and not text[:2].strip().startswith("1"):
                return None
            if width_ratio is not None and level == 1 and width_ratio > 0.8 and page_number > 1:
                return None
        else:
            strong_font = font_size >= body_font_size + 1.2
            strong_gap = (gap_before or 0.0) >= max(body_font_size * 0.9, 10.0)
            compact_width = width_ratio is not None and width_ratio <= 0.62
            if not _is_heading_like(text):
                return None
            if not (strong_font or bool(block.get("is_bold")) or strong_gap or compact_width or centered):
                return None
            if _is_table_like_cluster(page_blocks, block_index, body_font_size=body_font_size):
                return None
            block_type = "title" if (strong_font and strong_gap and page_number > 1) else "subtitle"
            if page_number == 1 and not has_document_title and centered and font_size >= body_font_size + 2.0:
                block_type = "title"
                level = 1
                confidence_value = max(confidence_value, 0.9)
                approximate = False
            else:
                level = level or (1 if strong_font and strong_gap and page_number > 1 else 2)
                confidence_value = max(confidence_value, 0.68 if level == 1 else 0.63)
                approximate = True

        if page_number == 1 and not has_document_title and font_size >= body_font_size + 1.8 and (centered or block_index <= 2) and not section_like:
            block_type = "title"
            level = 1
            confidence_value = max(confidence_value, 0.9)
            approximate = False

        if block_type == "title":
            level = level or 1
            confidence_value = max(confidence_value, 0.85)
        elif block_type == "subtitle":
            level = level or 2
            confidence_value = max(confidence_value, 0.8)
        else:
            return None

        if repeated_count >= 2 and confidence_value < 0.85:
            approximate = True

        if page_number == 1 and level == 1 and not has_document_title and font_size < body_font_size + 1 and not section_like:
            return None
        if level >= 3 and not section_like and canonical_repeat_count >= 2:
            return None

        return {
            "label": text,
            "level": level or 1,
            "page_number": page_number,
            "document_pdf_hash": pdf_hash,
            "source_label": source_label,
            "confidence": round(min(confidence_value, 0.99), 2),
            "approximate": approximate,
        }

    def _resolve_source_label(self, pdf_hash: str) -> str:
        normalized_hash = _normalize_pdf_hash(pdf_hash)
        if not normalized_hash:
            return "Untitled document"

        if normalized_hash not in self._source_index_by_hash:
            self._source_index_by_hash = {
                str(source.get("pdf_hash") or "").strip(): dict(source)
                for source in load_sources_index()
                if str(source.get("pdf_hash") or "").strip()
            }

        source = self._source_index_by_hash.get(normalized_hash) or {}
        label = _normalize_text(source.get("source") or source.get("title"))
        if label:
            return label
        return normalized_hash

    def _find_collection(self, snapshot: Dict[str, Any], collection_key: str) -> Optional[Dict[str, Any]]:
        collections = snapshot.get("collections") if isinstance(snapshot.get("collections"), list) else []
        for collection in collections:
            if _normalize_collection_key(collection.get("collection_key")) == collection_key:
                return collection
        return None

    def _collect_descendant_collection_keys(
        self,
        snapshot: Dict[str, Any],
        root_key: str,
    ) -> Set[str]:
        collections = snapshot.get("collections") if isinstance(snapshot.get("collections"), list) else []
        children_by_parent: Dict[str, List[str]] = {}
        for collection in collections:
            collection_key = _normalize_collection_key(collection.get("collection_key"))
            if not collection_key:
                continue
            parent_key = _normalize_collection_key(collection.get("parent_collection_key"))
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

    def _collect_collection_documents(
        self,
        snapshot: Dict[str, Any],
        collection_keys: Set[str],
    ) -> List[Dict[str, Any]]:
        items = snapshot.get("items") if isinstance(snapshot.get("items"), list) else []
        documents_by_hash: Dict[str, Dict[str, Any]] = {}

        for item in items:
            item_collection_keys = {
                _normalize_collection_key(value)
                for value in (item.get("collection_keys") or [])
                if _normalize_collection_key(value)
            }
            if not (item_collection_keys & collection_keys):
                continue

            pdf_hash = _normalize_pdf_hash(item.get("pdf_hash"))
            if not pdf_hash:
                continue
            documents_by_hash[pdf_hash] = {
                "pdf_hash": pdf_hash,
                "source_label": _normalize_text(item.get("title") or item.get("source")) or pdf_hash,
                "item_key": _normalize_text(item.get("item_key")),
            }

        return sorted(
            documents_by_hash.values(),
            key=lambda item: (_normalize_text(item.get("source_label") or "").casefold(), item.get("pdf_hash") or ""),
        )

    def _attach_collection_context(
        self,
        outline_items: Sequence[Dict[str, Any]],
        entry: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        pdf_hash = _normalize_pdf_hash(entry.get("pdf_hash"))
        source_label = _normalize_text(entry.get("source_label") or pdf_hash) or pdf_hash
        result: List[Dict[str, Any]] = []
        for item in outline_items:
            next_item = dict(item)
            next_item["document_pdf_hash"] = pdf_hash or next_item.get("document_pdf_hash")
            next_item["source_label"] = source_label or next_item.get("source_label")
            result.append(next_item)
        return result


document_outline_service = DocumentOutlineService()
