import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field, ValidationError
from rapidfuzz import fuzz

from backend.core.config import (
    COLOR_ALIASES,
    DEFAULT_THRESHOLD_DEFINITIONS,
    DEFAULT_THRESHOLD_EMBED,
    DEFAULT_THRESHOLD_EXAMPLES,
    DEFAULT_THRESHOLD_FALLBACK,
    DEFAULT_TOP_K,
    DEFAULT_TOP_K_DEFINITIONS,
    DEFAULT_TOP_K_EXAMPLES,
    MAX_TERM_SENTENCE_LEN,
)
from backend.core.errors import http_error
from backend.core.paths import GENERATED_DIR
from backend.schemas.api import SearchScopeListResponse
from backend.services.embedding_service import get_embedding_service
from backend.services.highlight_store import load_api_highlights, load_highlights_by_colors
from backend.services.search_scope_service import parse_scope_keys_param, search_scope_service


logger = logging.getLogger(__name__)
router = APIRouter()
_embedding_service = get_embedding_service()


class GroupHighlightsPayload(BaseModel):
    term: str = Field(..., min_length=1, max_length=200)
    top_k: int = Field(DEFAULT_TOP_K, ge=1, le=200)
    highlights: Optional[List[Dict[str, Any]]] = None
    format: str = Field("v1")


SEARCH_COLOR_ALIASES = {
    "yell": "Interesante",
    "yellow": "Interesante",
    "interesa": "Interesante",
    "interesante": "Interesante",
    "term": "Término clave",
    "green": "Término clave",
    "exam": "Ejemplo",
    "gray": "Ejemplo",
    "search": "Buscar",
    "red": "Buscar",
}


def get_encoder():
    return _embedding_service.get_encoder()


def get_reranker():
    return _embedding_service.get_reranker()


def parse_search_query(q: str) -> Dict[str, Any]:
    if not q:
        return {"query": "", "sources": [], "colors": [], "show_all_colors": False}

    mention_re = re.compile(r"@([^\s]+)")
    sources: List[str] = []
    colors: List[str] = []
    show_all_colors = False
    seen_sources = set()

    for raw in mention_re.findall(q):
        cleaned = raw.strip().strip(".,;:!?()[]{}<>\"'")
        if not cleaned:
            continue
        key = cleaned.lower()
        if key == "color":
            show_all_colors = True
            continue
        color = SEARCH_COLOR_ALIASES.get(key)
        if color:
            if color not in colors:
                colors.append(color)
            continue
        if key not in seen_sources:
            seen_sources.add(key)
            sources.append(cleaned)

    cleaned_query = mention_re.sub("", q)
    cleaned_query = re.sub(r"\s+", " ", cleaned_query).strip()
    return {"query": cleaned_query, "sources": sources, "colors": colors, "show_all_colors": show_all_colors}


def parse_csv_param(value: Optional[str]) -> List[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def normalize_color_key(value: str) -> str:
    import unicodedata

    normalized = unicodedata.normalize("NFD", value.strip().lower())
    return re.sub(r"[\u0300-\u036f]", "", normalized)


def canonicalize_color(value: str) -> str:
    key = normalize_color_key(value)
    alias = SEARCH_COLOR_ALIASES.get(key)
    return alias or value.strip()


def normalize_search_phrase(value: str) -> str:
    normalized = str(value or "").strip().casefold()
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def fuzzy_search_highlights(query: str, highlights: List[Dict[str, Any]], threshold: int = 80) -> List[Dict[str, Any]]:
    if not query:
        return [dict(highlight, relevance_score=1.0) for highlight in highlights]

    query_norm = normalize_search_phrase(query)
    query_terms = query_norm.split()
    results: List[Dict[str, Any]] = []
    for highlight in highlights:
        highlight_text = str(
            highlight.get("highlighted_text")
            or highlight.get("text")
            or highlight.get("display_text")
            or ""
        )
        embedded_text = str(highlight.get("embedded_text") or highlight.get("embedding_text") or "")
        candidates = [text for text in [highlight_text, embedded_text] if text]

        best_score = 0.0
        for text in candidates:
            normalized_text = normalize_search_phrase(text)
            if len(query_terms) > 1:
                if query_norm not in normalized_text:
                    continue
                score = 100.0
            else:
                score = float(fuzz.partial_ratio(query_norm, normalized_text))
            if score > best_score:
                best_score = score

        if best_score >= threshold:
            item = dict(highlight)
            item["relevance_score"] = best_score / 100.0
            results.append(item)

    results.sort(key=lambda item: item.get("relevance_score", 0), reverse=True)
    return results


def extract_match_context(query: str, embedded_text: str) -> Dict[str, str]:
    if not query or not embedded_text:
        return {"match": "", "context": ""}

    query_clean = query.strip()
    if not query_clean:
        return {"match": "", "context": ""}

    lower_text = embedded_text.lower()
    lower_query = query_clean.lower()
    index = lower_text.find(lower_query)
    if index == -1:
        return {"match": "", "context": ""}

    start = index
    end = index + len(query_clean)
    while end < len(embedded_text):
        character = embedded_text[end]
        if character in ".!?":
            end += 1
            break
        end += 1

    match = embedded_text[start:end].strip()
    context = embedded_text[end:].strip()

    if len(context) > 150:
        cutoff = context[:150]
        last_space = cutoff.rfind(" ")
        if last_space > 0:
            cutoff = cutoff[:last_space]
        context = cutoff.rstrip() + "..."

    return {"match": match, "context": context}


def group_by_upload_date(highlights: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def parse_upload_date(value: str) -> Optional[datetime]:
        if not value:
            return None
        cleaned = value.strip()
        try:
            if len(cleaned) == 10:
                return datetime.strptime(cleaned, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            cleaned = cleaned.replace("Z", "+00:00")
            parsed = datetime.fromisoformat(cleaned)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except Exception:
            return None

    def score_value(item: Dict[str, Any]) -> float:
        try:
            return float(item.get("relevance_score"))
        except Exception:
            return 0.0

    def label_for_date(date_value: datetime.date) -> str:
        today = datetime.now(timezone.utc).date()
        delta_days = (today - date_value).days
        if delta_days <= 0:
            return "Added today"
        if delta_days == 1:
            return "Added yesterday"
        if delta_days < 7:
            return f"Added {delta_days} days ago"
        if delta_days < 30:
            weeks = max(1, delta_days // 7)
            return f"Added {weeks} week{'s' if weeks != 1 else ''} ago"
        months = max(1, delta_days // 30)
        return f"Added {months} month{'s' if months != 1 else ''} ago"

    buckets: Dict[str, List[Dict[str, Any]]] = {}
    unknown: List[Dict[str, Any]] = []
    for highlight in highlights:
        upload_date = str(highlight.get("upload_date") or "").strip()
        parsed = parse_upload_date(upload_date)
        if not parsed:
            unknown.append(highlight)
            continue
        buckets.setdefault(parsed.date().isoformat(), []).append(highlight)

    groups: List[Dict[str, Any]] = []
    for date_key in sorted(buckets.keys(), reverse=True):
        items = sorted(buckets[date_key], key=score_value, reverse=True)
        date_obj = datetime.strptime(date_key, "%Y-%m-%d").date()
        groups.append(
            {
                "date_label": label_for_date(date_obj),
                "upload_date": date_key,
                "count": len(items),
                "highlights": items,
            }
        )

    if unknown:
        groups.append(
            {
                "date_label": "Unknown date",
                "upload_date": None,
                "count": len(unknown),
                "highlights": sorted(unknown, key=score_value, reverse=True),
            }
        )
    return groups


def load_yellow_highlights_from_generated_excel() -> List[Dict[str, Any]]:
    highlights = load_highlights_by_colors(["interesante", "ejemplo"])
    if not highlights:
        raise http_error(404, "NO_DATA", "No hay datos disponibles. Procesa PDFs primero.")
    return highlights


def compute_similarity_scores(
    term: str,
    highlights: List[Dict[str, Any]],
    color_filter: Optional[str] = None,
    term_embedding: Optional[Any] = None,
) -> List[Tuple[Dict[str, Any], float]]:
    if color_filter:
        color_filter_lc = color_filter.lower()
        target_colors = {color_filter_lc} | set(COLOR_ALIASES.get(color_filter_lc, set()))
        highlights = [highlight for highlight in highlights if highlight.get("color", "").lower() in target_colors]

    cache_path_npy = os.path.join(GENERATED_DIR, "highlights_embeddings.npy")
    cache_path_json = os.path.join(GENERATED_DIR, "highlights_metadata.json")

    if os.path.exists(cache_path_npy) and os.path.exists(cache_path_json):
        try:
            embeddings = np.load(cache_path_npy)
            if embeddings.ndim != 2:
                raise ValueError(f"Embeddings debe ser matriz 2D, es {embeddings.ndim}D")
            if embeddings.shape[1] != 1024:
                raise ValueError(f"Dimensión incorrecta: {embeddings.shape[1]} (esperado 1024)")

            with open(cache_path_json, "r", encoding="utf-8") as file:
                metadata = json.load(file)
            cached_highlights = metadata.get("highlights", [])
            if len(cached_highlights) != embeddings.shape[0]:
                raise ValueError(
                    f"Incoherencia: {len(cached_highlights)} highlights pero {embeddings.shape[0]} embeddings"
                )

            if term_embedding is None:
                encoder = get_encoder()
                term_query = _term_to_sentence(term)
                term_embedding = encoder.encode(term_query, normalize_embeddings=True)

            scores = np.dot(embeddings, term_embedding)
            result = []
            for cached_highlight, score in zip(cached_highlights, scores):
                matching = next((highlight for highlight in highlights if highlight.get("id") == cached_highlight.get("id")), None)
                if matching:
                    result.append((matching, float(score)))
            result.sort(key=lambda item: item[1], reverse=True)
            return result
        except Exception as exc:
            logger.warning("[search] Caché inválido, usando fallback: %s", exc)

    try:
        from sentence_transformers import util  # type: ignore
    except Exception:
        return [(highlight, SequenceMatcher(None, term.lower(), highlight.get("text", "").lower()).ratio()) for highlight in highlights]

    try:
        encoder = get_encoder()
        reranker = get_reranker()
    except Exception:
        return [(highlight, SequenceMatcher(None, term.lower(), highlight.get("text", "").lower()).ratio()) for highlight in highlights]

    term_query = _term_to_sentence(term)
    passages = [
        highlight.get("embedding_text") or highlight.get("text", "") or highlight.get("display_text", "")
        for highlight in highlights
    ]

    emb_query = encoder.encode(term_query, normalize_embeddings=True, convert_to_tensor=True)
    emb_passages = encoder.encode(passages, normalize_embeddings=True, convert_to_tensor=True)
    hits = util.semantic_search(emb_query, emb_passages, top_k=min(DEFAULT_TOP_K, len(passages)))[0]
    candidates = [(highlights[hit["corpus_id"]], float(hit["score"])) for hit in hits]

    pairs = [[term_query, candidate[0].get("text", "")] for candidate in candidates]
    rerank_scores = reranker.predict(pairs)
    reranked = list(zip(candidates, rerank_scores))
    reranked.sort(key=lambda item: float(item[1]), reverse=True)

    result: List[Tuple[Dict[str, Any], float]] = []
    for (highlight, _), rerank_score in reranked:
        try:
            score = float(rerank_score)
            probability = 1.0 / (1.0 + (2.718281828459045 ** (-score)))
        except Exception:
            probability = 0.0
        result.append((highlight, probability))
    return result


def calculate_block_status(highlights: List[Any]) -> str:
    return "assigned" if len(highlights) >= 2 else "empty"


def _term_to_sentence(term: str) -> str:
    text = term.strip()
    if any(punctuation in text for punctuation in (".", "!", "?")) and len(text.split()) > 6:
        return text[:MAX_TERM_SENTENCE_LEN]
    return f"{text}. Describe el concepto y sus usos en contexto."[:MAX_TERM_SENTENCE_LEN]


@router.get(
    "/api/search/scopes",
    response_model=SearchScopeListResponse,
    tags=["Search"],
    summary="Listar scopes de búsqueda para autocompletar con @",
)
async def list_search_scopes(
    q: str = Query("", description="Filtro de texto para label del scope"),
    types: Optional[str] = Query(None, description="CSV de tipos permitidos: folder,file"),
    limit: int = Query(50, ge=1, le=200, description="Máximo de scopes devueltos"),
):
    scope_types = parse_csv_param(types)
    scopes = search_scope_service.list_scopes(query=q, scope_types=scope_types, limit=limit)
    return {
        "scopes": scopes,
        "total": len(scopes),
    }


@router.get(
    "/api/highlights/search",
    tags=["Search"],
    summary="Búsqueda fuzzy y filtrado de highlights",
    description="""
    Búsqueda avanzada de highlights con fuzzy matching y filtros múltiples.
    """,
)
async def search_highlights(
    q: str = "",
    sources: Optional[str] = None,
    colors: Optional[str] = None,
    scope_keys: Optional[str] = None,
    fuzzy_threshold: int = 80,
    group_by: str = "upload_date",
    limit: int = 100,
):
    start_time = time.perf_counter()

    if fuzzy_threshold < 0 or fuzzy_threshold > 100:
        raise http_error(400, "INVALID_THRESHOLD", "fuzzy_threshold debe estar entre 0 y 100.")
    if group_by and group_by != "upload_date":
        raise http_error(400, "INVALID_GROUP_BY", "group_by soportado: upload_date.")
    limit = min(max(limit, 1), 100)

    parsed = parse_search_query(q or "")
    query = parsed.get("query", "")
    show_all_colors = bool(parsed.get("show_all_colors"))

    sources_list = parse_csv_param(sources)
    sources_list.extend(parsed.get("sources", []))
    colors_list = parse_csv_param(colors)
    colors_list.extend(parsed.get("colors", []))
    resolved_scope_keys = parse_scope_keys_param(scope_keys)
    scope_filters = search_scope_service.resolve_scope_filters(resolved_scope_keys)
    if scope_filters["root_collection_keys"]:
        search_scope_service.prime_folder_scopes(scope_filters["root_collection_keys"])

    seen_sources = set()
    sources_final: List[str] = []
    for source in sources_list:
        key = source.strip().lower()
        if key and key not in seen_sources:
            seen_sources.add(key)
            sources_final.append(source.strip())

    seen_colors = set()
    colors_final: List[str] = []
    for color in colors_list:
        if not color:
            continue
        canonical = canonicalize_color(color)
        key = normalize_color_key(canonical)
        if key not in seen_colors:
            seen_colors.add(key)
            colors_final.append(canonical)

    highlights = load_api_highlights(allow_cached=True)
    allowed_pdf_hashes = scope_filters["pdf_hashes"]
    allowed_zotero_item_keys = scope_filters["zotero_item_keys"]
    allowed_source_labels = {label.casefold() for label in scope_filters["source_labels"]}

    def matches_scope(highlight: Dict[str, Any]) -> bool:
        if not resolved_scope_keys:
            return True

        pdf_hash = str(highlight.get("pdf_hash") or "").strip()
        zotero_item_key = str(highlight.get("zotero_item_key") or "").strip()
        source_value = str(highlight.get("source") or highlight.get("article") or "").strip().casefold()

        if pdf_hash and pdf_hash in allowed_pdf_hashes:
            return True
        if zotero_item_key and zotero_item_key in allowed_zotero_item_keys:
            return True
        if source_value and source_value in allowed_source_labels:
            return True
        return False

    def matches_source(highlight: Dict[str, Any]) -> bool:
        if not sources_final:
            return True
        source_value = str(highlight.get("source") or highlight.get("article") or "").strip().lower()
        return bool(source_value) and any(source.lower() in source_value for source in sources_final)

    def matches_color(highlight: Dict[str, Any]) -> bool:
        if not colors_final:
            return True
        color_value = str(highlight.get("color") or "").strip()
        color_key = normalize_color_key(color_value)
        return any(color_key == normalize_color_key(color) for color in colors_final)

    filtered = [
        highlight
        for highlight in highlights
        if matches_scope(highlight) and matches_source(highlight) and matches_color(highlight)
    ]
    scored = fuzzy_search_highlights(query, filtered, threshold=fuzzy_threshold) if query else [dict(highlight, relevance_score=1.0) for highlight in filtered]

    results: List[Dict[str, Any]] = []
    for highlight in scored[:limit]:
        highlighted_text = str(highlight.get("highlighted_text") or highlight.get("text") or highlight.get("display_text") or "")
        embedded_text = str(highlight.get("embedded_text") or highlight.get("embedding_text") or highlighted_text)
        match_query = query if query else highlighted_text
        match_context = extract_match_context(match_query, embedded_text)
        if not match_context.get("match") and highlighted_text:
            match_context = extract_match_context(highlighted_text, embedded_text)
        results.append(
            {
                "id": str(highlight.get("id") or ""),
                "match": match_context.get("match", ""),
                "context": match_context.get("context", ""),
                "highlighted_text": highlighted_text,
                "embedded_text": embedded_text,
                "color": highlight.get("color"),
                "color_hex": highlight.get("color_hex"),
                "source": highlight.get("source") or highlight.get("article") or "",
                "page": highlight.get("page"),
                "relevance_score": highlight.get("relevance_score"),
                "upload_date": highlight.get("upload_date"),
            }
        )

    grouped_results = group_by_upload_date(results) if group_by == "upload_date" else []
    return {
        "grouped_results": grouped_results,
        "total": sum(group.get("count", 0) for group in grouped_results),
        "total_groups": len(grouped_results),
        "filters_applied": {
            "query": query,
            "sources": sources_final,
            "colors": colors_final,
            "scope_keys": resolved_scope_keys,
            "fuzzy_threshold": fuzzy_threshold,
            "group_by": group_by,
            "limit": limit,
            "show_all_colors": show_all_colors,
        },
        "query_time_ms": int((time.perf_counter() - start_time) * 1000),
    }


@router.post("/api/group-highlights")
async def group_highlights(payload: Request):
    try:
        body = await payload.json()
        data = GroupHighlightsPayload(**body)
    except ValidationError as exc:
        raise http_error(400, "INVALID_INPUT", exc.errors().__str__()) from exc
    except Exception:
        raise http_error(400, "INVALID_INPUT", "Cuerpo JSON inválido.")

    term = data.term.strip()

    if data.format == "v2":
        all_highlights = (
            load_highlights_by_colors(["interesante", "ejemplo"])
            if data.highlights is None
            else [
                {
                    "id": str(highlight.get("id") or index),
                    "text": str(highlight.get("text") or "").strip(),
                    "color": str(highlight.get("color") or "").strip(),
                    "embedding_text": highlight.get("embedding_text"),
                }
                for index, highlight in enumerate(data.highlights)
                if str(highlight.get("text") or "").strip()
            ]
        )

        if not all_highlights:
            return {
                "term": term,
                "definitions": [],
                "examples": [],
                "status_definitions": "empty",
                "status_examples": "empty",
                "description": None,
                "matched_count": {"definitions": 0, "examples": 0, "total": 0},
                "message": "No hay highlights disponibles",
            }

        term_embedding = get_encoder().encode(_term_to_sentence(term), normalize_embeddings=True)
        definitions_scored = compute_similarity_scores(
            term,
            all_highlights,
            color_filter="interesante",
            term_embedding=term_embedding,
        )
        examples_scored = compute_similarity_scores(
            term,
            all_highlights,
            color_filter="ejemplo",
            term_embedding=term_embedding,
        )

        definitions = [
            {
                "id": highlight["id"],
                "text": highlight["text"],
                "color": highlight["color"],
                "score": float(score),
                "embedding_text": highlight.get("embedding_text"),
            }
            for highlight, score in sorted(
                [(highlight, score) for highlight, score in definitions_scored if score >= DEFAULT_THRESHOLD_DEFINITIONS],
                key=lambda item: item[1],
                reverse=True,
            )[:DEFAULT_TOP_K_DEFINITIONS]
        ]

        examples = [
            {
                "id": highlight["id"],
                "text": highlight["text"],
                "color": highlight["color"],
                "score": float(score),
                "embedding_text": highlight.get("embedding_text"),
            }
            for highlight, score in sorted(
                [(highlight, score) for highlight, score in examples_scored if score >= DEFAULT_THRESHOLD_EXAMPLES],
                key=lambda item: item[1],
                reverse=True,
            )[:DEFAULT_TOP_K_EXAMPLES]
        ]

        status_definitions = calculate_block_status(definitions)
        status_examples = calculate_block_status(examples)
        description = None
        if status_definitions == "assigned" and definitions:
            joined = " ".join(item["text"].rstrip(".") for item in definitions)
            description = joined if joined.endswith(".") else f"{joined}."

        response = {
            "term": term,
            "definitions": definitions,
            "examples": examples,
            "status_definitions": status_definitions,
            "status_examples": status_examples,
            "description": description,
            "matched_count": {
                "definitions": len(definitions),
                "examples": len(examples),
                "total": len(definitions) + len(examples),
            },
        }
        if status_definitions == "empty" and status_examples == "empty":
            response["message"] = "Sin coincidencias para este término"
        return response

    highlights = (
        load_yellow_highlights_from_generated_excel()
        if data.highlights is None
        else [
            {
                "id": str(highlight.get("id") or index),
                "text": str(highlight.get("text") or "").strip(),
                "color": str(highlight.get("color") or "").strip(),
            }
            for index, highlight in enumerate(data.highlights)
            if str(highlight.get("text") or "").strip()
        ]
    )

    if not highlights:
        return {
            "term": term,
            "highlights": [],
            "description": "",
            "scores": [],
            "matched_count": 0,
            "message": "No hay highlights amarillos disponibles.",
        }

    scored = compute_similarity_scores(term, highlights)
    threshold = DEFAULT_THRESHOLD_EMBED if "sentence_transformers" in sys.modules else DEFAULT_THRESHOLD_FALLBACK
    matches = [(highlight, score) for highlight, score in scored if score >= threshold]
    matches.sort(key=lambda item: item[1], reverse=True)
    selected = [{"id": highlight["id"], "text": highlight["text"], "color": highlight["color"], "score": score} for highlight, score in matches[: data.top_k]]
    description = ""
    if selected:
        joined = " ".join(item["text"].rstrip(".") for item in selected)
        description = joined if joined.endswith(".") else f"{joined}."

    return {
        "term": term,
        "highlights": selected,
        "description": description,
        "scores": [item["score"] for item in selected],
        "matched_count": len(selected),
        "message": "OK" if selected else "Sin coincidencias por encima del umbral.",
    }
