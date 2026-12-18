from __future__ import annotations

import hashlib
import logging
import math
import re
from collections import Counter
from typing import Any, Dict, List, Optional

from backend.core.config import (
    SEMANTIC_SEARCH_CHUNKING_VERSION,
    SEMANTIC_SEARCH_DEFAULT_CHUNK_MAX_TOKENS,
    SEMANTIC_SEARCH_DEFAULT_CHUNK_MIN_TOKENS,
    SEMANTIC_SEARCH_DEFAULT_CHUNK_TARGET_TOKENS,
    SEMANTIC_SEARCH_DEFAULT_OVERLAP_RATIO,
    SEMANTIC_SEARCH_EMBEDDING_MODEL,
)
from backend.services.pdf_content_cache_service import pdf_content_cache_service


logger = logging.getLogger(__name__)

_PAGE_NUMBER_RE = re.compile(r"^(?:page\s+)?\d+(?:\s*(?:/|of)\s*\d+)?$", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")


def _normalize_text(value: Any) -> str:
    return _WHITESPACE_RE.sub(" ", str(value or "").strip())


def _normalize_key(value: str) -> str:
    return re.sub(r"\W+", " ", value.casefold()).strip()


class SemanticChunkingService:
    def build_source_document(self, source: Dict[str, Any]) -> Dict[str, Any]:
        pdf_hash = str(source.get("pdf_hash") or source.get("source_hash") or "").strip()
        content_result = pdf_content_cache_service.get_or_build_content(
            pdf_hash,
            pdf_path=str(source.get("pdf_path") or "").strip() or None,
        )
        blocks = self._extract_clean_blocks(content_result.content)
        sections = self._group_blocks_into_sections(blocks, default_title=str(source.get("title") or "Document"))
        return {
            "source_id": source.get("source_id"),
            "source_hash": source.get("source_hash"),
            "pdf_hash": pdf_hash,
            "title": source.get("title"),
            "source_label": source.get("source_label"),
            "language": source.get("language"),
            "sections": sections,
            "cached": content_result.cached,
        }

    def build_semantic_chunks(self, source_document: Dict[str, Any]) -> List[Dict[str, Any]]:
        source_id = str(source_document.get("source_id") or "").strip()
        source_hash = str(source_document.get("source_hash") or "").strip()
        title = str(source_document.get("title") or "Document").strip() or "Document"
        sections = source_document.get("sections") if isinstance(source_document.get("sections"), list) else []
        if not source_id or not source_hash or not sections:
            return []

        chunks: List[Dict[str, Any]] = []
        seen_chunk_keys: set[str] = set()
        for section_index, section in enumerate(sections):
            section_title = str(section.get("title") or title).strip() or title
            blocks = section.get("blocks") if isinstance(section.get("blocks"), list) else []
            section_chunks = self._chunk_section_blocks(
                title=title,
                section_title=section_title,
                source_id=source_id,
                source_hash=source_hash,
                blocks=blocks,
                section_index=section_index,
            )
            for chunk in section_chunks:
                dedupe_key = _normalize_key(str(chunk.get("chunk_text") or ""))
                if not dedupe_key or dedupe_key in seen_chunk_keys:
                    continue
                seen_chunk_keys.add(dedupe_key)
                chunks.append(chunk)

        chunks.sort(
            key=lambda item: (
                str(item.get("source_id") or ""),
                int(item.get("page") or 0),
                int((item.get("position") or {}).get("start_block_index") or 0),
            )
        )
        return chunks

    def _extract_clean_blocks(self, content: Dict[str, Any]) -> List[Dict[str, Any]]:
        pages = content.get("pages") if isinstance(content.get("pages"), list) else []
        raw_blocks: List[Dict[str, Any]] = []
        repeated_counter: Counter[str] = Counter()
        total_pages = len(pages)
        global_index = 0

        for page in pages:
            page_number = page.get("page_number")
            page_blocks = page.get("blocks") if isinstance(page.get("blocks"), list) else []
            seen_page_keys: set[str] = set()
            for block in page_blocks:
                text = _normalize_text(block.get("text"))
                block_type = _normalize_text(block.get("type") or "paragraph").lower() or "paragraph"
                if not text:
                    global_index += 1
                    continue
                normalized_key = _normalize_key(text)
                if normalized_key and len(text.split()) <= 12 and normalized_key not in seen_page_keys:
                    repeated_counter[normalized_key] += 1
                    seen_page_keys.add(normalized_key)
                raw_blocks.append(
                    {
                        "text": text,
                        "page": int(page_number or 0) or None,
                        "block_type": block_type,
                        "source_block_index": global_index,
                    }
                )
                global_index += 1

        repeated_keys = {
            key
            for key, count in repeated_counter.items()
            if count >= 3 and count >= math.ceil(max(1, total_pages) * 0.3)
        }
        clean_blocks: List[Dict[str, Any]] = []
        for block in raw_blocks:
            text = str(block.get("text") or "")
            normalized_key = _normalize_key(text)
            if normalized_key in repeated_keys:
                continue
            if _PAGE_NUMBER_RE.match(text):
                continue
            clean_blocks.append(block)
        return clean_blocks

    def _group_blocks_into_sections(
        self,
        blocks: List[Dict[str, Any]],
        *,
        default_title: str,
    ) -> List[Dict[str, Any]]:
        sections: List[Dict[str, Any]] = []
        current_title = default_title
        current_blocks: List[Dict[str, Any]] = []

        for block in blocks:
            block_type = str(block.get("block_type") or "paragraph").lower()
            if block_type in {"title", "subtitle", "heading"}:
                if current_blocks:
                    sections.append({"title": current_title, "blocks": current_blocks})
                    current_blocks = []
                current_title = str(block.get("text") or default_title).strip() or default_title
                continue
            current_blocks.append(block)

        if current_blocks:
            sections.append({"title": current_title, "blocks": current_blocks})
        return sections

    def _chunk_section_blocks(
        self,
        *,
        title: str,
        section_title: str,
        source_id: str,
        source_hash: str,
        blocks: List[Dict[str, Any]],
        section_index: int,
    ) -> List[Dict[str, Any]]:
        if not blocks:
            return []

        token_counts = [self._approx_token_count(str(block.get("text") or "")) for block in blocks]
        start = 0
        chunks: List[Dict[str, Any]] = []
        while start < len(blocks):
            end = start
            running_tokens = 0
            while end < len(blocks):
                next_tokens = token_counts[end]
                if end > start and running_tokens >= SEMANTIC_SEARCH_DEFAULT_CHUNK_MIN_TOKENS:
                    if running_tokens >= SEMANTIC_SEARCH_DEFAULT_CHUNK_TARGET_TOKENS:
                        break
                    if running_tokens + next_tokens > SEMANTIC_SEARCH_DEFAULT_CHUNK_MAX_TOKENS:
                        break
                running_tokens += next_tokens
                end += 1

            if end <= start:
                end = start + 1

            chunk_blocks = blocks[start:end]
            chunk_text = "\n".join(str(block.get("text") or "") for block in chunk_blocks).strip()
            if chunk_text:
                first_block = chunk_blocks[0]
                last_block = chunk_blocks[-1]
                position = {
                    "section_index": section_index,
                    "start_block_index": int(first_block.get("source_block_index") or 0),
                    "end_block_index": int(last_block.get("source_block_index") or 0),
                    "start_page": first_block.get("page"),
                    "end_page": last_block.get("page"),
                }
                chunk_id = self.build_chunk_id(
                    source_hash=source_hash,
                    position=position,
                    chunk_text=chunk_text,
                )
                embedded_text = self._build_embedded_text(title=title, section_title=section_title, chunk_text=chunk_text)
                chunks.append(
                    {
                        "chunk_id": chunk_id,
                        "source_id": source_id,
                        "source_hash": source_hash,
                        "pdf_hash": source_hash,
                        "title": title,
                        "source_title": title,
                        "section": section_title if section_title != title else None,
                        "page": first_block.get("page"),
                        "position": position,
                        "chunk_text": chunk_text,
                        "embedded_text": embedded_text,
                        "chunking_version": SEMANTIC_SEARCH_CHUNKING_VERSION,
                        "embedding_model_version": SEMANTIC_SEARCH_EMBEDDING_MODEL,
                    }
                )

            if end >= len(blocks):
                break

            overlap_target = max(1, int(running_tokens * SEMANTIC_SEARCH_DEFAULT_OVERLAP_RATIO))
            next_start = end
            overlap_tokens = 0
            while next_start > start and overlap_tokens < overlap_target:
                next_start -= 1
                overlap_tokens += token_counts[next_start]
            if next_start <= start:
                start = end
            else:
                start = next_start

        return chunks

    def build_chunk_id(
        self,
        *,
        source_hash: str,
        position: Dict[str, Any],
        chunk_text: str,
    ) -> str:
        base = "|".join(
            [
                source_hash,
                str(position.get("section_index") or 0),
                str(position.get("start_page") or 0),
                str(position.get("end_page") or 0),
                str(position.get("start_block_index") or 0),
                str(position.get("end_block_index") or 0),
                SEMANTIC_SEARCH_CHUNKING_VERSION,
                _normalize_key(chunk_text),
            ]
        )
        return f"chunk-{hashlib.sha1(base.encode('utf-8')).hexdigest()[:16]}"

    def _build_embedded_text(self, *, title: str, section_title: str, chunk_text: str) -> str:
        if section_title and section_title != title:
            return f"{title}\n{section_title}\n{chunk_text}"
        return f"{title}\n{chunk_text}"

    def _approx_token_count(self, text: str) -> int:
        words = [part for part in _normalize_text(text).split(" ") if part]
        return max(1, len(words))


semantic_chunking_service = SemanticChunkingService()
