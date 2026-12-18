from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence

import numpy as np

from backend.core.config import (
    SEMANTIC_SEARCH_DEFAULT_EXCERPT_COUNT,
    SEMANTIC_SEARCH_DEFAULT_EXCERPT_MAX_CHARS,
    SEMANTIC_SEARCH_EXCERPT_OVERLAP_SENTENCES,
    SEMANTIC_SEARCH_EXCERPT_SENTENCES_PER_WINDOW,
    SEMANTIC_SEARCH_MAX_WINDOWS_PER_CHUNK,
)
from backend.services.embedding_service import get_embedding_service
from backend.services.semantic_lexical_service import semantic_lexical_service
from backend.services.semantic_query_intent_service import QueryIntent
from backend.services.semantic_window_index_service import semantic_window_index_service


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


def _normalize_match_text(value: str) -> str:
    lowered = str(value or "").casefold()
    normalized = unicodedata.normalize("NFD", lowered)
    without_accents = "".join(character for character in normalized if unicodedata.category(character) != "Mn")
    return _WHITESPACE_RE.sub(" ", without_accents).strip()


@dataclass(frozen=True)
class _Span:
    text: str
    start_char: int
    end_char: int


class SemanticExcerptService:
    def __init__(self) -> None:
        self._embedding_service = get_embedding_service()

    def build_query_aware_excerpts_for_chunks(
        self,
        *,
        query: str,
        query_intent: QueryIntent,
        query_embedding: np.ndarray,
        chunks: Sequence[Dict[str, str]],
        max_chars: int = SEMANTIC_SEARCH_DEFAULT_EXCERPT_MAX_CHARS,
        top_n: int = SEMANTIC_SEARCH_DEFAULT_EXCERPT_COUNT,
        max_windows_per_chunk: int = SEMANTIC_SEARCH_MAX_WINDOWS_PER_CHUNK,
        build_debug: bool = False,
    ) -> Dict[str, Dict[str, Any]]:
        results: Dict[str, Dict[str, Any]] = {}
        all_windows: List[Dict[str, Any]] = []
        normalized_query = _normalize_match_text(query)
        capped_windows_per_chunk = max(1, int(max_windows_per_chunk))

        for chunk in chunks:
            chunk_id = str(chunk.get("chunk_id") or "")
            chunk_text = str(chunk.get("chunk_text") or "").strip()
            if not chunk_id:
                continue
            if not chunk_text:
                results[chunk_id] = {"excerpts": [], "best_debug": None}
                continue

            windows = self._build_windows(chunk_text)
            if not windows:
                excerpt = self._truncate_span(_Span(chunk_text, 0, len(chunk_text)), max_chars=max_chars)
                payload = self._format_excerpt(
                    chunk_id=chunk_id,
                    score=1.0,
                    span=excerpt,
                )
                results[chunk_id] = {
                    "excerpts": [payload],
                    "best_debug": self._build_debug(payload, query_intent, {}) if build_debug else None,
                }
                continue

            windows = self._preselect_windows(
                windows,
                query=normalized_query,
                query_intent=query_intent,
                max_windows_per_chunk=capped_windows_per_chunk,
            )
            for window in windows:
                span = self._truncate_span(window, max_chars=max_chars)
                if not span.text:
                    continue
                all_windows.append(
                    {
                        "chunk_id": chunk_id,
                        "span": span,
                        "text": span.text,
                    }
                )

        if not all_windows:
            return results

        precomputed = [window.get("embedding") for window in all_windows]
        if all(e is not None for e in precomputed):
            window_embeddings = np.vstack([np.asarray(e, dtype=np.float32) for e in precomputed])
        else:
            window_embeddings = self._embedding_service.encode_batch(
                [str(window["text"]) for window in all_windows],
                normalize=True,
            )
        lexical_scores = semantic_lexical_service.score_texts(query, [str(window["text"]) for window in all_windows])
        query_vector = np.asarray(query_embedding, dtype=np.float32).reshape(-1)
        dense_scores = np.matmul(window_embeddings, query_vector)

        scored_by_chunk: Dict[str, List[Dict[str, Any]]] = {}
        lexical_max_by_chunk: Dict[str, float] = {}
        for index, window in enumerate(all_windows):
            chunk_id = str(window["chunk_id"])
            lexical_score = float(lexical_scores[index]) if index < len(lexical_scores) else 0.0
            lexical_max_by_chunk[chunk_id] = max(lexical_max_by_chunk.get(chunk_id, 0.0), lexical_score)
            scored_by_chunk.setdefault(chunk_id, []).append(
                {
                    "span": window["span"],
                    "dense_score": float(dense_scores[index]),
                    "lexical_score": lexical_score,
                }
            )

        limit = max(1, min(int(top_n), 3))
        for chunk_id, windows in scored_by_chunk.items():
            selected_spans: List[_Span] = []
            excerpts: List[Dict[str, Any]] = []
            debug_entries: List[Dict[str, Any]] = []
            max_lexical_score = lexical_max_by_chunk.get(chunk_id, 0.0)
            ranked_windows = sorted(windows, key=lambda item: item["dense_score"], reverse=True)
            for window in ranked_windows:
                span = window["span"]
                if self._overlaps_existing(span, selected_spans):
                    continue
                debug_components = self._score_window(
                    query_intent=query_intent,
                    window_text=span.text,
                    dense_score=float(window["dense_score"]),
                    lexical_score=float(window["lexical_score"]),
                    max_lexical_score=max_lexical_score,
                )
                excerpt_payload = self._format_excerpt(
                    chunk_id=chunk_id,
                    score=float(debug_components["final_excerpt_score"]),
                    span=span,
                )
                selected_spans.append(span)
                excerpts.append(excerpt_payload)
                if build_debug:
                    debug_entries.append(self._build_debug(excerpt_payload, query_intent, debug_components))
                if len(excerpts) >= limit:
                    break

            if excerpts:
                combined = list(zip(excerpts, debug_entries)) if build_debug else [(excerpt, None) for excerpt in excerpts]
                combined.sort(
                    key=lambda item: (
                        -float(item[0].get("excerpt_score") or 0.0),
                        int(item[0].get("start_char") or 0),
                    )
                )
                ordered_excerpts = [item[0] for item in combined]
                ordered_debug_entries = [item[1] for item in combined if item[1] is not None]
                results[chunk_id] = {
                    "excerpts": ordered_excerpts,
                    "best_debug": ordered_debug_entries[0] if ordered_debug_entries else None,
                }
            else:
                results[chunk_id] = {"excerpts": [], "best_debug": None}

        return results

    def build_query_aware_excerpts(
        self,
        *,
        query: str,
        query_intent: QueryIntent,
        query_embedding: np.ndarray,
        chunk_id: str,
        chunk_text: str,
        max_chars: int = SEMANTIC_SEARCH_DEFAULT_EXCERPT_MAX_CHARS,
        top_n: int = SEMANTIC_SEARCH_DEFAULT_EXCERPT_COUNT,
    ) -> Dict[str, Any]:
        return self.build_query_aware_excerpts_for_chunks(
            query=query,
            query_intent=query_intent,
            query_embedding=query_embedding,
            chunks=[{"chunk_id": chunk_id, "chunk_text": chunk_text}],
            max_chars=max_chars,
            top_n=top_n,
        ).get(chunk_id, {"excerpts": [], "best_debug": None})

    def build_query_aware_excerpts_for_precomputed_windows(
        self,
        *,
        query: str,
        query_intent: QueryIntent,
        query_embedding: np.ndarray,
        windows_by_chunk_id: Dict[str, Sequence[Dict[str, Any]]],
        max_chars: int = SEMANTIC_SEARCH_DEFAULT_EXCERPT_MAX_CHARS,
        top_n: int = SEMANTIC_SEARCH_DEFAULT_EXCERPT_COUNT,
        max_windows_per_chunk: int = SEMANTIC_SEARCH_MAX_WINDOWS_PER_CHUNK,
        build_debug: bool = False,
    ) -> Dict[str, Dict[str, Any]]:
        results: Dict[str, Dict[str, Any]] = {}
        all_windows: List[Dict[str, Any]] = []
        normalized_query = _normalize_match_text(query)
        capped_windows_per_chunk = max(1, int(max_windows_per_chunk))

        for chunk_id, raw_windows in windows_by_chunk_id.items():
            normalized_chunk_id = str(chunk_id or "").strip()
            if not normalized_chunk_id:
                continue
            prepared_windows = self._prepare_precomputed_windows(raw_windows, max_chars=max_chars)
            if not prepared_windows:
                results[normalized_chunk_id] = {"excerpts": [], "best_debug": None}
                continue
            selected_windows = self._preselect_precomputed_windows(
                prepared_windows,
                query=normalized_query,
                query_intent=query_intent,
                max_windows_per_chunk=capped_windows_per_chunk,
            )
            for window in selected_windows:
                all_windows.append(dict(window, chunk_id=normalized_chunk_id))

        if not all_windows:
            return results

        precomputed = [window.get("embedding") for window in all_windows]
        if all(e is not None for e in precomputed):
            window_embeddings = np.vstack([np.asarray(e, dtype=np.float32) for e in precomputed])
        else:
            window_embeddings = self._embedding_service.encode_batch(
                [str(window["text"]) for window in all_windows],
                normalize=True,
            )
        lexical_scores = semantic_lexical_service.score_texts(query, [str(window["text"]) for window in all_windows])
        query_vector = np.asarray(query_embedding, dtype=np.float32).reshape(-1)
        dense_scores = np.matmul(window_embeddings, query_vector)

        scored_by_chunk: Dict[str, List[Dict[str, Any]]] = {}
        lexical_max_by_chunk: Dict[str, float] = {}
        for index, window in enumerate(all_windows):
            chunk_id = str(window["chunk_id"])
            lexical_score = float(lexical_scores[index]) if index < len(lexical_scores) else 0.0
            lexical_max_by_chunk[chunk_id] = max(lexical_max_by_chunk.get(chunk_id, 0.0), lexical_score)
            scored_by_chunk.setdefault(chunk_id, []).append(
                {
                    "window": window,
                    "dense_score": float(dense_scores[index]),
                    "lexical_score": lexical_score,
                }
            )

        limit = max(1, min(int(top_n), 3))
        for chunk_id, windows in scored_by_chunk.items():
            selected_spans: List[_Span] = []
            excerpts: List[Dict[str, Any]] = []
            debug_entries: List[Dict[str, Any]] = []
            max_lexical_score = lexical_max_by_chunk.get(chunk_id, 0.0)
            ranked_windows = sorted(windows, key=lambda item: item["dense_score"], reverse=True)
            for window_entry in ranked_windows:
                window = window_entry["window"]
                span = _Span(
                    text=str(window.get("text") or ""),
                    start_char=int(window.get("start_char") or 0),
                    end_char=int(window.get("end_char") or 0),
                )
                if self._overlaps_existing(span, selected_spans):
                    continue
                debug_components = self._score_window_from_normalized(
                    query_intent=query_intent,
                    normalized_window=str(window.get("normalized_text") or ""),
                    dense_score=float(window_entry["dense_score"]),
                    lexical_score=float(window_entry["lexical_score"]),
                    max_lexical_score=max_lexical_score,
                )
                excerpt_payload = self._format_excerpt(
                    chunk_id=chunk_id,
                    score=float(debug_components["final_excerpt_score"]),
                    span=span,
                )
                selected_spans.append(span)
                excerpts.append(excerpt_payload)
                if build_debug:
                    debug_entries.append(self._build_debug(excerpt_payload, query_intent, debug_components))
                if len(excerpts) >= limit:
                    break

            if excerpts:
                combined = list(zip(excerpts, debug_entries)) if build_debug else [(excerpt, None) for excerpt in excerpts]
                combined.sort(
                    key=lambda item: (
                        -float(item[0].get("excerpt_score") or 0.0),
                        int(item[0].get("start_char") or 0),
                    )
                )
                ordered_excerpts = [item[0] for item in combined]
                ordered_debug_entries = [item[1] for item in combined if item[1] is not None]
                results[chunk_id] = {
                    "excerpts": ordered_excerpts,
                    "best_debug": ordered_debug_entries[0] if ordered_debug_entries else None,
                }
            else:
                results[chunk_id] = {"excerpts": [], "best_debug": None}

        return results

    def _prepare_precomputed_windows(
        self,
        windows: Sequence[Dict[str, Any]],
        *,
        max_chars: int,
    ) -> List[Dict[str, Any]]:
        prepared: List[Dict[str, Any]] = []
        for window in windows:
            clipped = semantic_window_index_service.clip_window(dict(window), max_chars=max_chars)
            if not str(clipped.get("text") or "").strip():
                continue
            prepared.append(clipped)
        return prepared

    def _preselect_precomputed_windows(
        self,
        windows: Sequence[Dict[str, Any]],
        *,
        query: str,
        query_intent: QueryIntent,
        max_windows_per_chunk: int,
    ) -> List[Dict[str, Any]]:
        if len(windows) <= max_windows_per_chunk:
            return [dict(window) for window in windows]

        scored: List[tuple[float, int, Dict[str, Any]]] = []
        for index, window in enumerate(windows):
            normalized_window = str(window.get("normalized_text") or "")
            cue_features = window.get("cue_features") if isinstance(window.get("cue_features"), dict) else {}
            score = 0.0
            if query and query in normalized_window:
                score += 2.0
            if bool(cue_features.get("has_worker_anchor")) and bool(cue_features.get("has_agency_anchor")):
                score += 1.0
            score += self._relation_window_bonus(query_intent=query_intent, cue_features=cue_features)
            scored.append((score, index, dict(window)))

        scored.sort(key=lambda item: (-item[0], item[1]))
        selected = [item[2] for item in scored[:max_windows_per_chunk]]
        selected.sort(key=lambda window: (int(window.get("start_char") or 0), int(window.get("end_char") or 0)))
        return selected

    def _preselect_windows(
        self,
        windows: Sequence[_Span],
        *,
        query: str,
        query_intent: QueryIntent,
        max_windows_per_chunk: int,
    ) -> List[_Span]:
        if len(windows) <= max_windows_per_chunk:
            return list(windows)

        scored: List[tuple[float, int, _Span]] = []
        for index, window in enumerate(windows):
            normalized_window = _normalize_match_text(window.text)
            score = 0.0
            if query and query in normalized_window:
                score += 2.0
            score += 1.5 * len(self._match_cues(normalized_window, query_intent.required_cues))
            score += 1.0 * len(self._match_cues(normalized_window, query_intent.anchor_terms))
            if self._match_cues(normalized_window, query_intent.concept_terms):
                score += 0.5
            if self._match_cues(normalized_window, query_intent.opposite_cues):
                score -= 0.75
            scored.append((score, index, window))

        scored.sort(key=lambda item: (-item[0], item[1]))
        selected = [item[2] for item in scored[:max_windows_per_chunk]]
        selected.sort(key=lambda span: (span.start_char, span.end_char))
        return selected

    def _relation_window_bonus(self, *, query_intent: QueryIntent, cue_features: Dict[str, Any]) -> float:
        relation_type = str(query_intent.relation_type or "neutral")
        if relation_type == "loss_or_reduction":
            return (
                (1.5 if cue_features.get("has_loss_cue") else 0.0)
                + (0.75 if cue_features.get("has_control_cue") else 0.0)
                - (0.75 if cue_features.get("has_gain_cue") else 0.0)
                - (0.75 if cue_features.get("has_resistance_cue") else 0.0)
            )
        if relation_type == "gain_or_recovery":
            return (
                (1.5 if cue_features.get("has_gain_cue") else 0.0)
                + (0.75 if cue_features.get("has_resistance_cue") else 0.0)
                - (0.75 if cue_features.get("has_loss_cue") else 0.0)
                - (0.5 if cue_features.get("has_control_cue") else 0.0)
            )
        if relation_type == "constraint_or_control":
            return (
                (1.5 if cue_features.get("has_control_cue") else 0.0)
                + (0.75 if cue_features.get("has_loss_cue") else 0.0)
                - (0.5 if cue_features.get("has_resistance_cue") else 0.0)
            )
        if relation_type == "resistance_or_contestation":
            return (
                (1.5 if cue_features.get("has_resistance_cue") else 0.0)
                + (0.75 if cue_features.get("has_gain_cue") else 0.0)
                - (0.75 if cue_features.get("has_control_cue") else 0.0)
            )
        if relation_type == "lack_or_absence":
            return (
                (1.25 if cue_features.get("has_negation_cue") else 0.0)
                + (0.75 if cue_features.get("has_loss_cue") else 0.0)
            )
        return 0.0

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
        return _Span(text, start_char, end_char)

    def _truncate_span(self, span: _Span, *, max_chars: int) -> _Span:
        if len(span.text) <= max_chars:
            return span
        clipped = span.text[:max_chars].rstrip()
        last_space = clipped.rfind(" ")
        if last_space >= max(40, int(max_chars * 0.6)):
            clipped = clipped[:last_space].rstrip()
        end_char = span.start_char + len(clipped)
        return _Span(clipped, span.start_char, end_char)

    def _overlaps_existing(self, candidate: _Span, selected_spans: Sequence[_Span]) -> bool:
        for existing in selected_spans:
            overlap_start = max(candidate.start_char, existing.start_char)
            overlap_end = min(candidate.end_char, existing.end_char)
            overlap = max(0, overlap_end - overlap_start)
            if not overlap:
                continue
            candidate_length = max(1, candidate.end_char - candidate.start_char)
            existing_length = max(1, existing.end_char - existing.start_char)
            if overlap / min(candidate_length, existing_length) >= 0.6:
                return True
        return False

    def _format_excerpt(self, *, chunk_id: str, score: float, span: _Span) -> Dict[str, Any]:
        return {
            "excerpt_text": span.text,
            "excerpt_score": float(score),
            "start_char": int(span.start_char),
            "end_char": int(span.end_char),
            "parent_chunk_id": chunk_id,
        }

    def _score_window(
        self,
        *,
        query_intent: QueryIntent,
        window_text: str,
        dense_score: float,
        lexical_score: float,
        max_lexical_score: float,
    ) -> Dict[str, Any]:
        normalized_window = _WHITESPACE_RE.sub(" ", str(window_text or "").casefold()).strip()
        normalized_window = _normalize_match_text(normalized_window)
        return self._score_window_from_normalized(
            query_intent=query_intent,
            normalized_window=normalized_window,
            dense_score=dense_score,
            lexical_score=lexical_score,
            max_lexical_score=max_lexical_score,
        )

    def _score_window_from_normalized(
        self,
        *,
        query_intent: QueryIntent,
        normalized_window: str,
        dense_score: float,
        lexical_score: float,
        max_lexical_score: float,
    ) -> Dict[str, Any]:
        matched_required = self._match_cues(normalized_window, query_intent.required_cues)
        matched_opposite = self._match_cues(normalized_window, query_intent.opposite_cues)
        matched_anchors = self._match_cues(normalized_window, query_intent.anchor_terms)
        matched_concepts = self._match_cues(normalized_window, query_intent.concept_terms)

        dense_window_score = max(0.0, min(1.0, float(dense_score)))
        lexical_overlap_score = 0.0
        if max_lexical_score > 0:
            lexical_overlap_score = max(0.0, min(1.0, float(lexical_score) / max_lexical_score))
        required_cue_score = min(1.0, len(matched_required) / 2.0) if matched_required else 0.0
        anchor_score = min(1.0, len(matched_anchors) / 2.0) if matched_anchors else 0.0
        opposite_cue_penalty = 1.0 if matched_opposite else 0.0
        missing_relation_penalty = 0.0
        if query_intent.relation_type != "neutral" and matched_concepts and not matched_required:
            missing_relation_penalty = 1.0

        final_excerpt_score = (
            0.55 * dense_window_score
            + 0.20 * required_cue_score
            + 0.10 * anchor_score
            + 0.10 * lexical_overlap_score
            - 0.25 * opposite_cue_penalty
            - 0.15 * missing_relation_penalty
        )
        final_excerpt_score = max(0.0, min(1.0, final_excerpt_score))

        return {
            "dense_window_score": dense_window_score,
            "lexical_overlap_score": lexical_overlap_score,
            "required_cue_score": required_cue_score,
            "anchor_score": anchor_score,
            "opposite_cue_penalty": opposite_cue_penalty,
            "missing_relation_penalty": missing_relation_penalty,
            "matched_cues": matched_required,
            "opposite_cues": matched_opposite,
            "matched_anchors": matched_anchors,
            "final_excerpt_score": final_excerpt_score,
        }

    def _match_cues(self, normalized_window: str, cues: Sequence[str]) -> List[str]:
        matches: List[str] = []
        seen = set()
        for cue in cues:
            normalized_cue = _normalize_match_text(str(cue or ""))
            if not normalized_cue or normalized_cue in seen:
                continue
            if normalized_cue in normalized_window:
                seen.add(normalized_cue)
                matches.append(normalized_cue)
        return matches

    def _build_debug(
        self,
        excerpt_payload: Dict[str, Any],
        query_intent: QueryIntent,
        components: Dict[str, Any],
    ) -> Dict[str, Any]:
        matched_cues = list(components.get("matched_cues") or [])
        opposite_cues = list(components.get("opposite_cues") or [])
        explanation_parts = []
        if matched_cues:
            explanation_parts.append("contains required cues")
        if opposite_cues:
            explanation_parts.append("contains opposite cues")
        if components.get("missing_relation_penalty"):
            explanation_parts.append("mentions concept without required relation")
        explanation = ", ".join(explanation_parts) or "ranked by dense + lexical + intent-aware scoring"
        return {
            "relation_type": query_intent.relation_type,
            "dense_window_score": float(components.get("dense_window_score") or 0.0),
            "lexical_overlap_score": float(components.get("lexical_overlap_score") or 0.0),
            "required_cue_score": float(components.get("required_cue_score") or 0.0),
            "anchor_score": float(components.get("anchor_score") or 0.0),
            "opposite_cue_penalty": float(components.get("opposite_cue_penalty") or 0.0),
            "missing_relation_penalty": float(components.get("missing_relation_penalty") or 0.0),
            "matched_cues": matched_cues,
            "opposite_cues": opposite_cues,
            "explanation": explanation,
            "excerpt_start_char": int(excerpt_payload.get("start_char") or 0),
            "excerpt_end_char": int(excerpt_payload.get("end_char") or 0),
        }


semantic_excerpt_service = SemanticExcerptService()
