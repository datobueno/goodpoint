from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence

from backend.core.config import (
    SEMANTIC_SEARCH_DEFAULT_EXCERPT_MAX_CHARS,
    SEMANTIC_SEARCH_EXCERPT_OVERLAP_SENTENCES,
    SEMANTIC_SEARCH_EXCERPT_SENTENCES_PER_WINDOW,
    SEMANTIC_SEARCH_WINDOWING_VERSION,
)
from backend.services.semantic_query_intent_service import CONCEPT_GROUPS, ENTITY_GROUPS, RELATION_DEFINITIONS


_PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n+")
_WHITESPACE_RE = re.compile(r"\s+")
_ABBREVIATIONS = {
    "al",
    "approx",
    "art",
    "cf",
    "ch",
    "dr",
    "e.g",
    "etc",
    "fig",
    "i.e",
    "mr",
    "mrs",
    "ms",
    "no",
    "prof",
    "vs",
}
_WORKER_ANCHORS = tuple(ENTITY_GROUPS.get("workers", ()))
_AGENCY_ANCHORS = tuple(CONCEPT_GROUPS.get("agency", ()))
_LOSS_CUES = tuple(RELATION_DEFINITIONS.get("loss_or_reduction", {}).get("required_cues", ())) + tuple(
    RELATION_DEFINITIONS.get("loss_or_reduction", {}).get("triggers", ())
)
_GAIN_CUES = tuple(RELATION_DEFINITIONS.get("gain_or_recovery", {}).get("required_cues", ())) + tuple(
    RELATION_DEFINITIONS.get("gain_or_recovery", {}).get("triggers", ())
)
_CONTROL_CUES = tuple(RELATION_DEFINITIONS.get("constraint_or_control", {}).get("required_cues", ())) + tuple(
    RELATION_DEFINITIONS.get("constraint_or_control", {}).get("triggers", ())
)
_RESISTANCE_CUES = tuple(RELATION_DEFINITIONS.get("resistance_or_contestation", {}).get("required_cues", ())) + tuple(
    RELATION_DEFINITIONS.get("resistance_or_contestation", {}).get("triggers", ())
)
_NEGATION_CUES = (
    "no",
    "not",
    "without",
    "lack",
    "absence",
    "unable",
    "cannot",
    "sin",
    "falta",
    "ausencia",
)


def _normalize_text(value: str) -> str:
    lowered = str(value or "").casefold()
    normalized = unicodedata.normalize("NFD", lowered)
    without_accents = "".join(character for character in normalized if unicodedata.category(character) != "Mn")
    return _WHITESPACE_RE.sub(" ", without_accents).strip()


@dataclass(frozen=True)
class _Span:
    text: str
    start_char: int
    end_char: int


class SemanticWindowIndexService:
    def build_windows_for_chunks(self, chunks: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        windows: List[Dict[str, Any]] = []
        for chunk in chunks:
            windows.extend(self.build_windows_for_chunk(chunk))
        return windows

    def build_windows_for_chunk(self, chunk: Dict[str, Any]) -> List[Dict[str, Any]]:
        chunk_id = str(chunk.get("chunk_id") or "").strip()
        source_hash = str(chunk.get("source_hash") or "").strip()
        if not chunk_id or not source_hash:
            return []

        chunk_text = str(chunk.get("chunk_text") or "").strip()
        if not chunk_text:
            return []

        spans = self._build_windows(chunk_text)
        if not spans:
            spans = [_Span(chunk_text, 0, len(chunk_text))]

        windows: List[Dict[str, Any]] = []
        for rank, span in enumerate(spans):
            normalized_text = _normalize_text(span.text)
            if not normalized_text:
                continue
            windows.append(
                {
                    "window_id": self._build_window_id(chunk_id=chunk_id, start_char=span.start_char, end_char=span.end_char, text=span.text),
                    "chunk_id": chunk_id,
                    "source_id": chunk.get("source_id"),
                    "source_hash": source_hash,
                    "window_rank": rank,
                    "text": span.text,
                    "normalized_text": normalized_text,
                    "start_char": int(span.start_char),
                    "end_char": int(span.end_char),
                    "token_count": len(normalized_text.split()),
                    "windowing_version": SEMANTIC_SEARCH_WINDOWING_VERSION,
                    "cue_features": self._extract_cue_features(normalized_text),
                }
            )
        return windows

    def clip_window(self, window: Dict[str, Any], *, max_chars: int = SEMANTIC_SEARCH_DEFAULT_EXCERPT_MAX_CHARS) -> Dict[str, Any]:
        text = str(window.get("text") or "")
        start_char = int(window.get("start_char") or 0)
        end_char = int(window.get("end_char") or 0)
        span = self._truncate_span(_Span(text=text, start_char=start_char, end_char=end_char), max_chars=max_chars)
        normalized_text = _normalize_text(span.text)
        clipped = dict(window)
        clipped["text"] = span.text
        clipped["normalized_text"] = normalized_text
        clipped["start_char"] = int(span.start_char)
        clipped["end_char"] = int(span.end_char)
        clipped["token_count"] = len(normalized_text.split())
        return clipped

    def _extract_cue_features(self, normalized_text: str) -> Dict[str, bool]:
        return {
            "has_worker_anchor": self._contains_any(normalized_text, _WORKER_ANCHORS),
            "has_agency_anchor": self._contains_any(normalized_text, _AGENCY_ANCHORS),
            "has_loss_cue": self._contains_any(normalized_text, _LOSS_CUES),
            "has_gain_cue": self._contains_any(normalized_text, _GAIN_CUES),
            "has_control_cue": self._contains_any(normalized_text, _CONTROL_CUES),
            "has_resistance_cue": self._contains_any(normalized_text, _RESISTANCE_CUES),
            "has_negation_cue": self._contains_any(normalized_text, _NEGATION_CUES),
        }

    def _contains_any(self, normalized_text: str, candidates: Sequence[str]) -> bool:
        return any(_normalize_text(candidate) in normalized_text for candidate in candidates if candidate)

    def _build_window_id(self, *, chunk_id: str, start_char: int, end_char: int, text: str) -> str:
        digest = hashlib.sha1(f"{chunk_id}|{start_char}|{end_char}|{_normalize_text(text)}".encode("utf-8")).hexdigest()
        return f"window-{digest[:16]}"

    def _build_windows(self, chunk_text: str) -> List[_Span]:
        windows: List[_Span] = []
        seen: set[tuple[int, int]] = set()
        for paragraph in self._extract_paragraphs(chunk_text):
            sentence_spans = self._extract_sentence_spans(paragraph.text, base_offset=paragraph.start_char)
            if len(sentence_spans) < 2:
                key = (paragraph.start_char, paragraph.end_char)
                if key not in seen:
                    seen.add(key)
                    windows.append(paragraph)
                continue
            step = max(1, SEMANTIC_SEARCH_EXCERPT_SENTENCES_PER_WINDOW - SEMANTIC_SEARCH_EXCERPT_OVERLAP_SENTENCES)
            for start in range(0, len(sentence_spans), step):
                subset = sentence_spans[start:start + SEMANTIC_SEARCH_EXCERPT_SENTENCES_PER_WINDOW]
                if not subset:
                    continue
                window = self._merge_spans(subset)
                key = (window.start_char, window.end_char)
                if key in seen:
                    continue
                seen.add(key)
                windows.append(window)
                if start + SEMANTIC_SEARCH_EXCERPT_SENTENCES_PER_WINDOW >= len(sentence_spans):
                    break
        return windows

    def _extract_paragraphs(self, chunk_text: str) -> List[_Span]:
        spans: List[_Span] = []
        last_end = 0
        for match in _PARAGRAPH_SPLIT_RE.finditer(chunk_text):
            spans.extend(self._span_from_range(chunk_text, last_end, match.start()))
            last_end = match.end()
        spans.extend(self._span_from_range(chunk_text, last_end, len(chunk_text)))
        return spans

    def _extract_sentence_spans(self, text: str, *, base_offset: int) -> List[_Span]:
        spans: List[_Span] = []
        sentence_start = 0
        index = 0
        text_length = len(text)
        while index < text_length:
            character = text[index]
            if character in ".!?":
                if self._is_sentence_boundary(text, index):
                    spans.extend(self._span_from_range(text, sentence_start, index + 1, base_offset=base_offset))
                    sentence_start = index + 1
            elif character == "\n":
                spans.extend(self._span_from_range(text, sentence_start, index, base_offset=base_offset))
                sentence_start = index + 1
            index += 1
        spans.extend(self._span_from_range(text, sentence_start, text_length, base_offset=base_offset))
        return spans

    def _span_from_range(self, text: str, start: int, end: int, *, base_offset: int = 0) -> List[_Span]:
        raw = text[start:end]
        normalized = _WHITESPACE_RE.sub(" ", raw).strip()
        if not normalized:
            return []
        leading_trim = len(raw) - len(raw.lstrip())
        absolute_start = base_offset + start + leading_trim
        absolute_end = absolute_start + len(normalized)
        return [_Span(normalized, absolute_start, absolute_end)]

    def _is_sentence_boundary(self, text: str, punctuation_index: int) -> bool:
        if punctuation_index <= 0:
            return False
        previous_slice = text[:punctuation_index]
        token_match = re.search(r"([A-Za-z][A-Za-z.]*)\s*$", previous_slice)
        if token_match:
            token = token_match.group(1).strip(".").casefold()
            if token in _ABBREVIATIONS:
                return False
        if (
            text[punctuation_index] == "."
            and punctuation_index > 0
            and punctuation_index + 1 < len(text)
            and text[punctuation_index - 1].isdigit()
            and text[punctuation_index + 1].isdigit()
        ):
            return False
        next_index = punctuation_index + 1
        while next_index < len(text) and text[next_index].isspace():
            next_index += 1
        if next_index >= len(text):
            return True
        return text[next_index].isupper() or text[next_index].isdigit() or text[next_index] in "\"'([{"

    def _merge_spans(self, spans: Sequence[_Span]) -> _Span:
        start_char = int(spans[0].start_char)
        end_char = int(spans[-1].end_char)
        text = " ".join(span.text for span in spans).strip()
        return _Span(text=text, start_char=start_char, end_char=end_char)

    def _truncate_span(self, span: _Span, *, max_chars: int) -> _Span:
        if len(span.text) <= max_chars:
            return span
        clipped = span.text[:max_chars].rstrip()
        last_space = clipped.rfind(" ")
        if last_space >= max(40, int(max_chars * 0.6)):
            clipped = clipped[:last_space].rstrip()
        end_char = span.start_char + len(clipped)
        return _Span(text=clipped, start_char=span.start_char, end_char=end_char)


semantic_window_index_service = SemanticWindowIndexService()
