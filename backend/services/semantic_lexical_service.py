from __future__ import annotations

import math
import re
from typing import Dict, List, Optional, Sequence

import numpy as np


_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def _tokenize(text: str) -> List[str]:
    return [token.casefold() for token in _TOKEN_RE.findall(str(text or ""))]


class _SimpleBm25:
    def __init__(self, documents: Sequence[str]) -> None:
        self._tokenized = [_tokenize(document) for document in documents]
        self._doc_freqs: List[Dict[str, int]] = []
        self._idf: Dict[str, float] = {}
        self._doc_lengths = [len(tokens) for tokens in self._tokenized]
        self._avgdl = sum(self._doc_lengths) / max(1, len(self._doc_lengths))
        self._build()

    def _build(self) -> None:
        document_frequency: Dict[str, int] = {}
        for tokens in self._tokenized:
            frequencies: Dict[str, int] = {}
            for token in tokens:
                frequencies[token] = frequencies.get(token, 0) + 1
            self._doc_freqs.append(frequencies)
            for token in frequencies:
                document_frequency[token] = document_frequency.get(token, 0) + 1

        document_count = max(1, len(self._tokenized))
        for token, frequency in document_frequency.items():
            self._idf[token] = math.log(1 + (document_count - frequency + 0.5) / (frequency + 0.5))

    def get_scores(self, query: str) -> List[float]:
        query_tokens = _tokenize(query)
        if not query_tokens:
            return [0.0 for _ in self._tokenized]
        k1 = 1.5
        b = 0.75
        scores: List[float] = []
        for doc_index, frequencies in enumerate(self._doc_freqs):
            score = 0.0
            dl = self._doc_lengths[doc_index] or 1
            for token in query_tokens:
                freq = frequencies.get(token, 0)
                if not freq:
                    continue
                idf = self._idf.get(token, 0.0)
                numerator = freq * (k1 + 1)
                denominator = freq + k1 * (1 - b + b * dl / max(1e-6, self._avgdl))
                score += idf * numerator / denominator
            scores.append(score)
        return scores


class SemanticLexicalService:
    def __init__(self) -> None:
        self._cache: Dict[str, Dict[str, object]] = {}
        self._text_cache: Dict[str, Dict[str, object]] = {}

    def get_chunk_scores(
        self,
        *,
        query: str,
        state: Dict[str, object],
        allowed_positions: Optional[Sequence[int]] = None,
        top_k: int,
    ) -> List[Dict[str, object]]:
        records = state.get("records") if isinstance(state.get("records"), list) else []
        chunk_by_id = state.get("chunk_by_id") if isinstance(state.get("chunk_by_id"), dict) else {}
        corpus_version = str(state.get("corpus_version") or "")
        cache_key = corpus_version or f"records-{len(records)}"
        scorer = self._get_or_build_cache(cache_key, records, chunk_by_id)
        scores = scorer["scorer"].get_scores(query)  # type: ignore[union-attr]
        if allowed_positions is None:
            candidate_positions = [index for index, score in enumerate(scores) if score > 0.0]
        else:
            allowed_set = {int(value) for value in allowed_positions}
            candidate_positions = [index for index, score in enumerate(scores) if score > 0.0 and index in allowed_set]
        ranked_positions = sorted(candidate_positions, key=lambda item: scores[item], reverse=True)[: max(1, top_k)]
        results: List[Dict[str, object]] = []
        for rank, position in enumerate(ranked_positions, start=1):
            chunk_id = str(scorer["chunk_ids"][position])  # type: ignore[index]
            results.append(
                {
                    "position": position,
                    "chunk_id": chunk_id,
                    "score": float(scores[position]),
                    "rank": rank,
                }
            )
        return results

    def score_texts(
        self,
        query: str,
        texts: Sequence[str],
        *,
        cache_key: Optional[str] = None,
    ) -> List[float]:
        if not texts:
            return []
        if cache_key:
            cache_entry = self._get_or_build_text_cache(cache_key, texts)
            scorer = cache_entry["scorer"]  # type: ignore[assignment]
        else:
            scorer = _SimpleBm25(texts)
        return scorer.get_scores(query)

    def _get_or_build_cache(
        self,
        cache_key: str,
        records: Sequence[Dict[str, object]],
        chunk_by_id: Dict[str, Dict[str, object]],
    ) -> Dict[str, object]:
        cached = self._cache.get(cache_key)
        if cached is not None and int(cached.get("record_count") or 0) == len(records):
            return cached
        chunk_ids: List[str] = []
        documents: List[str] = []
        for record in records:
            chunk_id = str(record.get("chunk_id") or "")
            chunk = chunk_by_id.get(chunk_id) or {}
            chunk_ids.append(chunk_id)
            documents.append(str(chunk.get("chunk_text") or ""))
        cache_entry: Dict[str, object] = {
            "record_count": len(records),
            "chunk_ids": chunk_ids,
            "scorer": _SimpleBm25(documents),
        }
        self._cache[cache_key] = cache_entry
        return cache_entry

    def _get_or_build_text_cache(
        self,
        cache_key: str,
        texts: Sequence[str],
    ) -> Dict[str, object]:
        cached = self._text_cache.get(cache_key)
        if cached is not None and int(cached.get("text_count") or 0) == len(texts):
            return cached
        cache_entry: Dict[str, object] = {
            "text_count": len(texts),
            "scorer": _SimpleBm25(texts),
        }
        self._text_cache[cache_key] = cache_entry
        return cache_entry


semantic_lexical_service = SemanticLexicalService()
