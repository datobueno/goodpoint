from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

import fitz

from backend.services.pdf_content import find_pdf_path_by_hash
from backend.services.pdf_content_cache_service import pdf_content_cache_service
from backend.services.semantic_source_service import semantic_source_service


PARSER_VERSION = 2
_WHITESPACE_RE = re.compile(r"\s+")
_NON_WORD_RE = re.compile(r"\W+")
_COMPACT_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_FIGURE_CAPTION_RE = re.compile(
    r"^\s*((?:figure|fig\.)\s*\d+[A-Za-z]?)\s*[:.\-]?\s*(.+)$",
    re.IGNORECASE,
)
_ABSTRACT_HEADINGS = {
    "abstract",
    "summary",
    "executive summary",
}
_CONCLUSION_HEADINGS = {
    "conclusion",
    "conclusions",
    "conclusions and recommendations",
    "concluding remarks",
    "concluding discussion",
    "closing remarks",
    "discussion",
    "discussion and conclusion",
    "discussion and conclusions",
    "discussion and recommendations",
    "discussion and implications",
    "general discussion",
    "general discussion and conclusions",
    "practical implications",
    "theoretical implications",
    "implications",
    "final remarks",
}
_SECTION_STOP_HEADINGS = {
    "references",
    "appendix",
    "appendices",
    "acknowledgements",
    "acknowledgments",
    "bibliography",
    "supplementary material",
    "supplemental material",
}
_INTRODUCTION_HEADINGS = {
    "introduction",
    "1 introduction",
    "background",
    "1 background",
}
_ABSTRACT_STOP_HEADINGS = _INTRODUCTION_HEADINGS | {
    "keywords",
    "method",
    "methods",
    "materials and methods",
    "results",
    "findings",
    "discussion",
}
_MAJOR_SECTION_HEADINGS = (
    _ABSTRACT_HEADINGS
    | _CONCLUSION_HEADINGS
    | _INTRODUCTION_HEADINGS
    | _SECTION_STOP_HEADINGS
    | {
        "method",
        "methods",
        "materials and methods",
        "results",
        "findings",
        "related work",
        "limitations",
        "future work",
        "research hypotheses",
    }
)
_LEADING_SECTION_NUMBER_RE = re.compile(r"^\d+(?:\.\d+){0,3}\s+")
_INLINE_SECTION_PREFIX_RE = re.compile(r"^\s*([A-Za-z][A-Za-z\s]{2,50})\s*:\s*(.+)$")
_NUMERIC_ARTIFACT_RE = re.compile(r"^\d{3,}$")
_PAGE_COUNTER_RE = re.compile(r"^\s*\d+\s+of\s+\d+\s*$", re.IGNORECASE)
_KEYWORDS_PREFIX_RE = re.compile(r"^\s*keywords?\s*[:\-]", re.IGNORECASE)
_CONTACT_META_RE = re.compile(r"(?:@|https?://|www\.|doi[:\s])", re.IGNORECASE)
_PUBLICATION_META_RE = re.compile(
    r"(?:journal homepage|published online|submit your article|view related articles|view crossmark data|full terms|to cite this article|received|accepted|copyright|open access|license|issn:?)",
    re.IGNORECASE,
)
_AFFILIATION_RE = re.compile(
    r"(?:university|institute|department|school|faculty|laboratory|centre|center|college|hospital|journal|conference|press|proceedings|portugal|switzerland|singapore|united states|uk|italy)\b",
    re.IGNORECASE,
)
_FRONT_MATTER_NOISE_RE = re.compile(
    r"(?:a r t i c l e i n f o|article info|corresponding author|orcid|funding|acknowledg|conflict of interest|disclosure statement)",
    re.IGNORECASE,
)
_INLINE_SECTION_START_RE = re.compile(
    r"^\s*(methods?|materials and methods|results|findings|discussion|conclusions?|references)\b[\s:\-]",
    re.IGNORECASE,
)
_MAX_ABSTRACT_CHARS = 4000
_MAX_CONCLUSIONS_CHARS = 6000
_MIN_FALLBACK_SECTION_CHARS = 220


def _normalize_text(value: Any) -> str:
    return _WHITESPACE_RE.sub(" ", str(value or "").strip())


def _normalize_heading_text(value: Any) -> str:
    text = _normalize_text(value)
    tokens = text.split()
    if len(tokens) >= 4 and all(len(token) == 1 and token.isalpha() for token in tokens):
        return "".join(tokens)
    return text


def _normalize_key(value: Any) -> str:
    return _NON_WORD_RE.sub(" ", _normalize_heading_text(value).casefold()).strip()


def _compact_key(value: Any) -> str:
    return _COMPACT_NON_ALNUM_RE.sub("", _normalize_heading_text(value).casefold())


def _dedupe_strings(values: Iterable[str]) -> List[str]:
    seen: Set[str] = set()
    deduped: List[str] = []
    for value in values:
        normalized = _normalize_key(value)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(_normalize_text(value))
    return deduped


def _strip_leading_section_number(value: Any) -> str:
    return _LEADING_SECTION_NUMBER_RE.sub("", _normalize_heading_text(value)).strip()


class StructuredSourceParserService:
    def parse_source(self, source: Dict[str, Any]) -> Dict[str, Any]:
        pdf_hash = _normalize_text(source.get("pdf_hash") or source.get("source_hash"))
        if not pdf_hash:
            raise ValueError("source pdf_hash/source_hash is required")

        content_result = pdf_content_cache_service.get_or_build_content(
            pdf_hash,
            pdf_path=_normalize_text(source.get("pdf_path")) or None,
        )
        content = content_result.content if isinstance(content_result.content, dict) else {}
        blocks = self._flatten_blocks(content)
        if not blocks:
            blocks = self._extract_raw_text_blocks_from_pdf(pdf_hash)
        title = _normalize_text(source.get("title") or source.get("source_label") or pdf_hash) or pdf_hash
        toc = self._normalize_toc(content.get("toc"))

        abstract = self._extract_named_section(
            blocks,
            heading_keys=_ABSTRACT_HEADINGS,
            stop_heading_keys=_ABSTRACT_STOP_HEADINGS | _SECTION_STOP_HEADINGS,
            max_chars=_MAX_ABSTRACT_CHARS,
        )
        toc_abstract = self._extract_toc_guided_section(
            blocks,
            toc,
            heading_keys=_ABSTRACT_HEADINGS,
            stop_heading_keys=_ABSTRACT_STOP_HEADINGS | _SECTION_STOP_HEADINGS,
            max_chars=_MAX_ABSTRACT_CHARS,
        )
        abstract = self._prefer_section(abstract, toc_abstract, min_length=220)
        abstract = self._prefer_section(abstract, self._extract_preamble_abstract(blocks, toc), min_length=220)

        conclusions = self._extract_named_section(
            blocks,
            heading_keys=_CONCLUSION_HEADINGS,
            stop_heading_keys=_SECTION_STOP_HEADINGS,
            max_chars=_MAX_CONCLUSIONS_CHARS,
        )
        conclusions = self._prefer_section(
            conclusions,
            self._extract_toc_guided_section(
                blocks,
                toc,
                heading_keys=_CONCLUSION_HEADINGS,
                stop_heading_keys=_SECTION_STOP_HEADINGS,
                max_chars=_MAX_CONCLUSIONS_CHARS,
            ),
            min_length=260,
        )

        figures = self._extract_figures_from_blocks(blocks)
        return {
            "source_id": _normalize_text(source.get("source_id")) or pdf_hash,
            "source_hash": pdf_hash,
            "pdf_hash": pdf_hash,
            "source_title": title,
            "parser_version": PARSER_VERSION,
            "content_cached": bool(content_result.cached),
            "summary": {
                "abstract": abstract,
                "conclusions": conclusions,
                "figures": figures,
                "toc": toc,
            },
            "coverage": {
                "has_embedded_toc": bool(toc),
                "has_abstract": abstract is not None,
                "has_conclusions": conclusions is not None,
                "figure_count": len(figures),
            },
        }

    def parse_source_by_hash(self, source_hash: str) -> Dict[str, Any]:
        normalized_hash = _normalize_text(source_hash)
        if not normalized_hash:
            raise ValueError("source_hash is required")
        for source in semantic_source_service.list_materialized_sources([normalized_hash]):
            if _normalize_text(source.get("pdf_hash")) == normalized_hash:
                return self.parse_source(source)
        raise ValueError(f"source '{normalized_hash}' not found")

    def _flatten_blocks(self, content: Dict[str, Any]) -> List[Dict[str, Any]]:
        pages = content.get("pages") if isinstance(content.get("pages"), list) else []
        flattened: List[Dict[str, Any]] = []
        for page in pages:
            page_number = page.get("page_number")
            page_blocks = page.get("blocks") if isinstance(page.get("blocks"), list) else []
            for index, block in enumerate(page_blocks):
                text = _normalize_text(block.get("text"))
                if not text:
                    continue
                flattened.append(
                    {
                        "text": text,
                        "page": int(page_number or 0) or None,
                        "type": _normalize_text(block.get("type") or "paragraph").lower() or "paragraph",
                        "level": int(block.get("level") or 0) or None,
                        "index": index,
                    }
                )
        return flattened

    def _extract_named_section(
        self,
        blocks: Sequence[Dict[str, Any]],
        *,
        heading_keys: Set[str],
        stop_heading_keys: Set[str],
        max_chars: int,
    ) -> Optional[Dict[str, Any]]:
        for index, block in enumerate(blocks):
            heading_match = self._match_heading(block, heading_keys)
            if not heading_match:
                continue
            section = self._collect_section_from_index(
                blocks,
                start_index=index,
                heading_match=heading_match,
                stop_heading_keys=stop_heading_keys,
                max_chars=max_chars,
            )
            if section:
                return section
        return None

    def _match_heading(self, block: Dict[str, Any], heading_keys: Set[str]) -> Optional[Dict[str, Any]]:
        text = _normalize_text(block.get("text"))
        if not text:
            return None

        normalized_text = _normalize_key(text)
        compact_text = _compact_key(text)
        normalized_without_number = _normalize_key(_strip_leading_section_number(text))
        compact_without_number = _compact_key(_strip_leading_section_number(text))

        if self._matches_heading_key(normalized_text, compact_text, heading_keys) and self._is_heading_block(block):
            return {"confidence": 0.96, "inline_body": None, "heading_label": text}
        if self._matches_heading_key(normalized_without_number, compact_without_number, heading_keys) and self._is_heading_block(block):
            return {
                "confidence": 0.92,
                "inline_body": None,
                "heading_label": _strip_leading_section_number(text),
            }

        inline_match = _INLINE_SECTION_PREFIX_RE.match(text)
        if inline_match:
            inline_heading = _normalize_key(inline_match.group(1))
            inline_compact = _compact_key(inline_match.group(1))
            if self._matches_heading_key(inline_heading, inline_compact, heading_keys):
                return {
                    "confidence": 0.9,
                    "inline_body": _normalize_text(inline_match.group(2)) or None,
                    "heading_label": _normalize_text(inline_match.group(1)),
                }

        stripped_text = _strip_leading_section_number(text)
        for heading in heading_keys:
            heading_text = _normalize_heading_text(heading)
            if text.casefold().startswith(f"{heading_text.casefold()} "):
                return {
                    "confidence": 0.88,
                    "inline_body": text[len(heading_text) :].strip(" :-") or None,
                    "heading_label": heading_text,
                }
            if stripped_text.casefold().startswith(f"{heading_text.casefold()} "):
                return {
                    "confidence": 0.88,
                    "inline_body": stripped_text[len(heading_text) :].strip(" :-") or None,
                    "heading_label": heading_text,
                }
        return None

    def _matches_heading_key(self, normalized_text: str, compact_text: str, heading_keys: Set[str]) -> bool:
        for heading in heading_keys:
            if normalized_text == _normalize_key(heading):
                return True
            if compact_text and compact_text == _compact_key(heading):
                return True
        return False

    def _is_heading_block(self, block: Dict[str, Any]) -> bool:
        block_type = _normalize_text(block.get("type")).lower()
        if block_type in {"title", "subtitle", "heading"}:
            return True
        return self._looks_like_heading_text(block.get("text"))

    def _looks_like_heading_text(self, value: Any) -> bool:
        text = _normalize_text(value)
        if not text or len(text) > 160:
            return False
        if _PAGE_COUNTER_RE.match(text) or _NUMERIC_ARTIFACT_RE.match(text):
            return False
        if _CONTACT_META_RE.search(text) or _PUBLICATION_META_RE.search(text):
            return False
        words = text.split()
        if len(words) > 16:
            return False
        if _LEADING_SECTION_NUMBER_RE.match(text):
            return True
        compact = _compact_key(text)
        if compact and compact in {_compact_key(item) for item in _MAJOR_SECTION_HEADINGS}:
            return True
        title_like_words = sum(1 for word in words if word[:1].isupper() or word.isupper() or word[:1].isdigit())
        return len(words) <= 10 and title_like_words >= max(1, len(words) // 2)

    def _collect_section_from_index(
        self,
        blocks: Sequence[Dict[str, Any]],
        *,
        start_index: int,
        heading_match: Dict[str, Any],
        stop_heading_keys: Set[str],
        max_chars: int,
    ) -> Optional[Dict[str, Any]]:
        current_block = blocks[start_index]
        collected: List[str] = []
        start_page = current_block.get("page")
        end_page = current_block.get("page")
        inline_body = _normalize_text(heading_match.get("inline_body"))
        if inline_body:
            collected.append(inline_body)

        for next_block in blocks[start_index + 1 :]:
            if self._is_section_boundary(next_block, stop_heading_keys=stop_heading_keys):
                break
            if not self._is_substantive_text(next_block):
                continue
            collected.append(_normalize_text(next_block.get("text")))
            end_page = next_block.get("page") or end_page
            if sum(len(item) for item in collected) >= max_chars:
                break

        merged_text = self._clip_section_text("\n\n".join(self._coalesce_paragraphs(collected)).strip(), max_chars=max_chars)
        if not merged_text:
            return None
        return {
            "text": merged_text,
            "page_start": start_page,
            "page_end": end_page,
            "confidence": float(heading_match.get("confidence") or 0.0),
            "heading": _normalize_text(heading_match.get("heading_label") or current_block.get("text")),
        }

    def _extract_toc_guided_section(
        self,
        blocks: Sequence[Dict[str, Any]],
        toc: Sequence[Dict[str, Any]],
        *,
        heading_keys: Set[str],
        stop_heading_keys: Set[str],
        max_chars: int,
    ) -> Optional[Dict[str, Any]]:
        if not toc or not blocks:
            return None

        for item_index, item in enumerate(toc):
            title = _normalize_text(item.get("title"))
            stripped_title = _strip_leading_section_number(title)
            if not self._matches_heading_key(_normalize_key(stripped_title), _compact_key(stripped_title), heading_keys):
                continue

            start_page = int(item.get("page_number") or 0)
            if start_page <= 0:
                continue

            next_page = None
            for next_item in toc[item_index + 1 :]:
                candidate_page = int(next_item.get("page_number") or 0)
                if candidate_page > start_page:
                    next_page = candidate_page
                    break

            page_blocks = [
                block
                for block in blocks
                if int(block.get("page") or 0) >= start_page and (next_page is None or int(block.get("page") or 0) < next_page)
            ]
            if not page_blocks:
                continue

            for local_index, block in enumerate(page_blocks):
                heading_match = self._match_heading(block, heading_keys)
                if not heading_match:
                    continue
                section = self._collect_section_from_index(
                    page_blocks,
                    start_index=local_index,
                    heading_match=heading_match,
                    stop_heading_keys=stop_heading_keys,
                    max_chars=max_chars,
                )
                if section:
                    section["confidence"] = max(0.8, float(section.get("confidence") or 0.0))
                    return section

            fallback = self._build_section_from_blocks(
                page_blocks,
                heading_label=stripped_title or title,
                confidence=0.76,
                max_chars=max_chars,
                stop_heading_keys=stop_heading_keys,
            )
            if fallback:
                return fallback
        return None

    def _prefer_section(
        self,
        primary: Optional[Dict[str, Any]],
        candidate: Optional[Dict[str, Any]],
        *,
        min_length: int,
    ) -> Optional[Dict[str, Any]]:
        if candidate is None:
            return primary
        if primary is None:
            return candidate
        primary_len = len(str(primary.get("text") or ""))
        candidate_len = len(str(candidate.get("text") or ""))
        if primary_len < min_length <= candidate_len:
            return candidate
        if candidate_len > max(primary_len + 200, int(primary_len * 1.6)):
            return candidate
        return primary

    def _extract_preamble_abstract(
        self,
        blocks: Sequence[Dict[str, Any]],
        toc: Sequence[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        if not blocks:
            return None

        boundary_index = self._find_first_section_boundary_index(blocks, toc)
        candidate_blocks = blocks[:boundary_index] if boundary_index is not None else list(blocks[:20])
        candidate_blocks = [
            block
            for block in candidate_blocks
            if int(block.get("page") or 0) <= 2 and self._is_substantive_text(block)
        ]
        fallback = self._build_section_from_blocks(
            candidate_blocks,
            heading_label="Preamble fallback",
            confidence=0.72,
            max_chars=_MAX_ABSTRACT_CHARS,
            stop_heading_keys=_ABSTRACT_STOP_HEADINGS | _SECTION_STOP_HEADINGS,
        )
        if fallback and len(str(fallback.get("text") or "")) >= _MIN_FALLBACK_SECTION_CHARS:
            return fallback
        return None

    def _find_first_section_boundary_index(
        self,
        blocks: Sequence[Dict[str, Any]],
        toc: Sequence[Dict[str, Any]],
    ) -> Optional[int]:
        preferred_titles: List[str] = []
        for item in toc:
            title = _strip_leading_section_number(item.get("title"))
            if not title:
                continue
            if self._matches_heading_key(_normalize_key(title), _compact_key(title), _ABSTRACT_HEADINGS):
                continue
            preferred_titles.append(title)

        for index, block in enumerate(blocks):
            text = _normalize_text(block.get("text"))
            if not text:
                continue
            if self._is_section_boundary(block, stop_heading_keys=_ABSTRACT_STOP_HEADINGS | _SECTION_STOP_HEADINGS):
                return index
            normalized = _normalize_key(text)
            compact = _compact_key(text)
            for title in preferred_titles[:6]:
                if normalized == _normalize_key(title) or compact == _compact_key(title):
                    return index
            if _INLINE_SECTION_START_RE.match(text):
                return index
        return None

    def _is_section_boundary(self, block: Dict[str, Any], *, stop_heading_keys: Set[str]) -> bool:
        text = _normalize_text(block.get("text"))
        if not text:
            return False
        normalized = _normalize_key(_strip_leading_section_number(text))
        compact = _compact_key(_strip_leading_section_number(text))
        if self._matches_heading_key(normalized, compact, stop_heading_keys | _MAJOR_SECTION_HEADINGS):
            return self._is_heading_block(block) or _INLINE_SECTION_START_RE.match(text) is not None
        if _KEYWORDS_PREFIX_RE.match(text):
            return True
        if _INLINE_SECTION_START_RE.match(text):
            return True
        return False

    def _is_substantive_text(self, block: Dict[str, Any]) -> bool:
        text = _normalize_text(block.get("text"))
        if not text:
            return False
        if _NUMERIC_ARTIFACT_RE.match(text) or _PAGE_COUNTER_RE.match(text):
            return False
        if _CONTACT_META_RE.search(text) or _PUBLICATION_META_RE.search(text):
            return False
        if _FRONT_MATTER_NOISE_RE.search(text):
            return False
        if _AFFILIATION_RE.search(text) and len(text.split()) <= 18:
            return False
        if len(text) < 40 and not text.endswith((".", "?", "!")):
            return False
        if text.count(",") >= 4 and len(text.split()) <= 24:
            return False
        return True

    def _build_section_from_blocks(
        self,
        blocks: Sequence[Dict[str, Any]],
        *,
        heading_label: str,
        confidence: float,
        max_chars: int,
        stop_heading_keys: Set[str],
    ) -> Optional[Dict[str, Any]]:
        collected: List[str] = []
        start_page = None
        end_page = None
        for block in blocks:
            if self._is_section_boundary(block, stop_heading_keys=stop_heading_keys):
                break
            if not self._is_substantive_text(block):
                continue
            text = _normalize_text(block.get("text"))
            if start_page is None:
                start_page = block.get("page")
            end_page = block.get("page") or end_page
            collected.append(text)
            if sum(len(item) for item in collected) >= max_chars:
                break
        merged = self._clip_section_text("\n\n".join(self._coalesce_paragraphs(collected)).strip(), max_chars=max_chars)
        if not merged:
            return None
        return {
            "text": merged,
            "page_start": start_page,
            "page_end": end_page or start_page,
            "confidence": confidence,
            "heading": _normalize_text(heading_label),
        }

    def _clip_section_text(self, text: str, *, max_chars: int) -> str:
        normalized = _normalize_text(text)
        if len(normalized) <= max_chars:
            return normalized
        clipped = normalized[:max_chars].rstrip()
        last_stop = max(clipped.rfind(". "), clipped.rfind("? "), clipped.rfind("! "))
        if last_stop > max_chars // 2:
            return clipped[: last_stop + 1].strip()
        return clipped

    def _coalesce_paragraphs(self, paragraphs: Sequence[str]) -> List[str]:
        coalesced: List[str] = []
        buffer: List[str] = []
        for paragraph in paragraphs:
            normalized = _normalize_text(paragraph)
            if not normalized:
                if buffer:
                    coalesced.append(" ".join(buffer).strip())
                    buffer = []
                continue
            if len(normalized) <= 120 and not normalized.endswith((".", "?", "!", ":", ";")):
                buffer.append(normalized)
                continue
            if buffer:
                buffer.append(normalized)
                coalesced.append(" ".join(buffer).strip())
                buffer = []
                continue
            coalesced.append(normalized)
        if buffer:
            coalesced.append(" ".join(buffer).strip())
        return _dedupe_strings(coalesced)

    def _normalize_toc(self, toc: Any) -> List[Dict[str, Any]]:
        if not isinstance(toc, list):
            return []
        normalized_items: List[Dict[str, Any]] = []
        for item in toc:
            if not isinstance(item, dict):
                continue
            title = _normalize_text(item.get("title"))
            page_number = int(item.get("page_number") or 0)
            level = int(item.get("level") or 0)
            if not title or page_number <= 0 or level <= 0:
                continue
            normalized_items.append(
                {
                    "level": level,
                    "title": title,
                    "page_number": page_number,
                }
            )
        return normalized_items

    def _extract_raw_text_blocks_from_pdf(self, pdf_hash: str) -> List[Dict[str, Any]]:
        pdf_path = find_pdf_path_by_hash(pdf_hash)
        if not pdf_path:
            return []

        blocks: List[Dict[str, Any]] = []
        document = fitz.open(pdf_path)
        try:
            for page_index in range(len(document)):
                page = document[page_index]
                raw_text = page.get_text("text")
                if not _normalize_text(raw_text):
                    continue
                paragraphs = [part.strip() for part in re.split(r"\n\s*\n", raw_text) if part.strip()]
                for paragraph_index, paragraph in enumerate(paragraphs):
                    normalized = _normalize_text(paragraph)
                    if not normalized:
                        continue
                    blocks.append(
                        {
                            "text": normalized,
                            "page": page_index + 1,
                            "type": "paragraph",
                            "level": None,
                            "index": paragraph_index,
                        }
                    )
        finally:
            document.close()
        return blocks

    def _extract_figures_from_blocks(self, blocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        seen_keys: Set[str] = set()
        figures: List[Dict[str, Any]] = []
        index = 0
        while index < len(blocks):
            block = blocks[index]
            text = str(block.get("text") or "")
            match = _FIGURE_CAPTION_RE.match(text)
            if not match:
                index += 1
                continue
            label = _normalize_text(match.group(1)).replace("Fig.", "Figure").replace("fig.", "Figure")
            caption_parts = [_normalize_text(match.group(2))]
            next_index = index + 1
            while next_index < len(blocks):
                next_text = _normalize_text(str(blocks[next_index].get("text") or ""))
                if not next_text or _FIGURE_CAPTION_RE.match(next_text) or len(next_text) > 180:
                    break
                caption_parts.append(next_text)
                if next_text.endswith("."):
                    next_index += 1
                    break
                next_index += 1
            caption = _normalize_text(" ".join(caption_parts))
            normalized_key = _normalize_key(f"{label} {caption}")
            if caption and normalized_key not in seen_keys:
                seen_keys.add(normalized_key)
                figures.append({
                    "figure_id": f"figure-{len(figures) + 1}",
                    "label": label,
                    "caption": caption,
                    "page": int(block.get("page") or 0),
                    "confidence": 0.75,
                    "anchor_text": text,
                })
            index = max(index + 1, next_index)
        return figures

    def _extract_figures_from_pdf(self, pdf_hash: str) -> List[Dict[str, Any]]:
        pdf_path = find_pdf_path_by_hash(pdf_hash)
        if not pdf_path:
            return []

        seen_keys: Set[str] = set()
        figures: List[Dict[str, Any]] = []
        document = fitz.open(pdf_path)
        try:
            for page_index in range(len(document)):
                page = document[page_index]
                text_dict = page.get_text("dict")
                raw_blocks = text_dict.get("blocks", []) if isinstance(text_dict, dict) else []
                text_blocks = [
                    {
                        "text": self._extract_text_from_text_block(block),
                        "bbox": block.get("bbox"),
                    }
                    for block in raw_blocks
                    if block.get("type") == 0
                ]
                index = 0
                while index < len(text_blocks):
                    current = text_blocks[index]
                    text = current.get("text") or ""
                    match = _FIGURE_CAPTION_RE.match(text)
                    if not match:
                        index += 1
                        continue

                    label = _normalize_text(match.group(1)).replace("Fig.", "Figure").replace("fig.", "Figure")
                    caption_parts = [_normalize_text(match.group(2))]
                    current_bbox = current.get("bbox") if isinstance(current.get("bbox"), (list, tuple)) else None
                    next_index = index + 1
                    while next_index < len(text_blocks):
                        next_block = text_blocks[next_index]
                        next_text = _normalize_text(next_block.get("text"))
                        if not next_text or _FIGURE_CAPTION_RE.match(next_text):
                            break
                        if len(next_text) > 180:
                            break
                        next_bbox = next_block.get("bbox") if isinstance(next_block.get("bbox"), (list, tuple)) else None
                        if current_bbox and next_bbox:
                            vertical_gap = float(next_bbox[1]) - float(current_bbox[3])
                            if vertical_gap > 24:
                                break
                        caption_parts.append(next_text)
                        current_bbox = next_bbox or current_bbox
                        if next_text.endswith("."):
                            next_index += 1
                            break
                        next_index += 1

                    caption = _normalize_text(" ".join(caption_parts))
                    normalized_key = _normalize_key(f"{label} {caption}")
                    if not caption or normalized_key in seen_keys:
                        index = max(index + 1, next_index)
                        continue
                    seen_keys.add(normalized_key)
                    figures.append(
                        {
                            "figure_id": f"figure-{len(figures) + 1}",
                            "label": label,
                            "caption": caption,
                            "page": page_index + 1,
                            "confidence": 0.82,
                            "anchor_text": text,
                        }
                    )
                    index = max(index + 1, next_index)
        finally:
            document.close()
        return figures

    def _extract_text_from_text_block(self, block: Dict[str, Any]) -> str:
        lines = block.get("lines") if isinstance(block.get("lines"), list) else []
        line_texts: List[str] = []
        for line in lines:
            spans = line.get("spans") if isinstance(line.get("spans"), list) else []
            span_text = "".join(str(span.get("text") or "") for span in spans).strip()
            if span_text:
                line_texts.append(span_text)
        return _normalize_text(" ".join(line_texts))


structured_source_parser_service = StructuredSourceParserService()
