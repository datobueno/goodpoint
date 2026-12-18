"""Unified search router - Búsqueda en contenido completo (blocks + highlights)."""

import json
import logging
import math
import os
import time
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from fastapi import APIRouter, Query

from backend.core.config import (
    BLOCKS_FINAL_TOP_K,
    BLOCKS_RERANK_MIN_SCORE_RAW,
    BLOCKS_RETRIEVAL_TOP_K,
    DEFAULT_THRESHOLD_EMBED,
)
from backend.core.paths import GENERATED_DIR
from backend.schemas.api import UnifiedSearchResponse, UnifiedSearchResult
from backend.services.block_service import block_service
from backend.services.embedding_service import get_embedding_service
from backend.services.highlight_store import load_api_highlights
from backend.services.search_scope_service import parse_scope_keys_param, search_scope_service


logger = logging.getLogger(__name__)
router = APIRouter()
_embedding_service = get_embedding_service()

BLOCK_QUERY_EXPANSION_RULES: Tuple[Dict[str, Tuple[str, ...]], ...] = (
    {
        "triggers": (
            "dangerous",
            "danger",
            "unsafe",
            "harm",
            "harmful",
            "trauma",
            "violence",
            "abuse",
            "content moderation",
            "data workers",
            "platform workers",
        ),
        "terms": (
            "harmful work",
            "psychological harm",
            "trauma",
            "violence",
            "abuse",
            "content moderation",
            "unsafe tasks",
            "platform workers",
            "daño psicologico",
            "moderacion de contenido",
            "trabalho perigoso",
            "moderação de conteúdo",
        ),
    },
    {
        "triggers": (
            "accountability",
            "responsibility",
            "liability",
            "governance",
            "transparency",
            "company",
            "companies",
            "corporate",
        ),
        "terms": (
            "corporate accountability",
            "corporate responsibility",
            "legal liability",
            "transparency",
            "governance",
            "industry responsibility",
            "responsabilidad corporativa",
            "rendicion de cuentas empresarial",
            "responsabilidade corporativa",
            "governanca corporativa",
        ),
    },
)


def get_reranker():
    """Obtener reranker cross-encoder."""
    return _embedding_service.get_reranker()


def _normalize_match_text(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value.casefold())
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def _sigmoid(score: float) -> float:
    if score >= 0:
        z = math.exp(-score)
        return 1.0 / (1.0 + z)
    z = math.exp(score)
    return z / (1.0 + z)


def expand_query_for_blocks(query: str) -> List[str]:
    """
    Expandir queries conceptuales para retrieval de blocks.

    La query original siempre va primero y se usa luego en el reranker final.
    """
    normalized_query = _normalize_match_text(query)
    expanded = [query.strip()]
    seen = {normalized_query}

    for rule in BLOCK_QUERY_EXPANSION_RULES:
        if not any(trigger in normalized_query for trigger in rule["triggers"]):
            continue
        for term in rule["terms"]:
            normalized_term = _normalize_match_text(term)
            if normalized_term in seen:
                continue
            seen.add(normalized_term)
            expanded.append(term)

    return [term for term in expanded if term]


def load_blocks_from_cache() -> List[Dict[str, Any]]:
    """Cargar blocks desde el caché de embeddings."""
    cache_path_json = os.path.join(GENERATED_DIR, "highlights_metadata.json")

    if not os.path.exists(cache_path_json):
        return []

    try:
        with open(cache_path_json, "r", encoding="utf-8") as file:
            metadata = json.load(file)

        all_items = metadata.get("highlights", [])
        blocks = [
            {
                "id": f"block-{idx}",
                "text": item.get("text", ""),
                "page": item.get("page", 1),
                "block_type": item.get("block_type", "paragraph"),
                "pdf_hash": item.get("pdf_hash", ""),
                "source_type": "block",
                "is_highlighted": False,
            }
            for idx, item in enumerate(all_items)
            if item.get("source_type") == "block"
        ]

        logger.info("[search] Cargados %d blocks desde caché", len(blocks))
        return blocks
    except Exception as exc:
        logger.warning("[search] Error cargando blocks: %s", exc)
        return []


def load_embeddings_matrix() -> Optional[np.ndarray]:
    """Cargar matriz de embeddings desde caché."""
    cache_path_npy = os.path.join(GENERATED_DIR, "highlights_embeddings.npy")

    if not os.path.exists(cache_path_npy):
        return None

    try:
        embeddings = np.load(cache_path_npy)
        if embeddings.ndim != 2 or embeddings.shape[1] != 1024:
            logger.warning(
                "[search] Embeddings con shape inválido: %s",
                embeddings.shape,
            )
            return None

        logger.info("[search] Cargada matriz de embeddings: %s", embeddings.shape)
        return embeddings
    except Exception as exc:
        logger.warning("[search] Error cargando embeddings: %s", exc)
        return None


def retrieve_candidates_with_embeddings(
    queries: Sequence[str],
    items: List[Dict[str, Any]],
    embeddings: np.ndarray,
    limit: int,
    min_score: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """
    Recuperar candidatos por embeddings.

    Cuando se pasan varias queries, cada item conserva el mejor score y la query
    expandida que lo recuperó.
    """
    if not queries or not items:
        return []

    if len(items) != embeddings.shape[0]:
        logger.warning(
            "[search] Incoherencia: %d items pero %d embeddings",
            len(items),
            embeddings.shape[0],
        )
        return []

    encoder = _embedding_service.get_encoder()
    query_embeddings = encoder.encode(list(queries), normalize_embeddings=True)
    if query_embeddings.ndim == 1:
        query_embeddings = query_embeddings.reshape(1, -1)

    scores_matrix = np.matmul(embeddings, query_embeddings.T)
    best_query_indices = np.argmax(scores_matrix, axis=1)
    best_scores = scores_matrix[np.arange(scores_matrix.shape[0]), best_query_indices]
    ranked_indices = np.argsort(best_scores)[::-1]

    results: List[Dict[str, Any]] = []
    for idx in ranked_indices:
        score = float(best_scores[idx])
        if min_score is not None and score < min_score:
            break

        result = dict(items[int(idx)])
        result["embedding_score"] = score
        result["similarity_score"] = score
        result["retrieval_query"] = queries[int(best_query_indices[idx])]
        results.append(result)

        if len(results) >= limit:
            break

    return results


def enrich_block_with_source(block: Dict[str, Any]) -> Dict[str, Any]:
    """Agregar información del source (nombre del PDF) al block."""
    pdf_hash = block.get("pdf_hash", "")

    if not pdf_hash:
        block["source"] = "Unknown"
        return block

    try:
        from backend.services.pdf_content import find_pdf_path_by_hash

        pdf_path = find_pdf_path_by_hash(pdf_hash)
        if pdf_path:
            block["source"] = os.path.basename(pdf_path)
        else:
            block["source"] = f"PDF-{pdf_hash[:8]}"
    except Exception:
        block["source"] = f"PDF-{pdf_hash[:8]}"

    return block


def is_useful_block_candidate(block: Dict[str, Any]) -> bool:
    """Filtrar blocks demasiado cortos o genéricos antes del retrieval."""
    text = str(block.get("text") or "").strip()
    if not text:
        return False

    words = text.split()
    block_type = str(block.get("block_type") or "paragraph").strip().lower()
    min_words = 4 if block_type in {"title", "subtitle"} else 8
    return len(words) >= min_words


def format_search_result(item: Dict[str, Any]) -> UnifiedSearchResult:
    """Formatear un item como UnifiedSearchResult."""
    final_score = item.get("reranker_score", item.get("similarity_score", 0.0))
    return UnifiedSearchResult(
        id=item.get("id", ""),
        text=item.get("text", "") or item.get("highlighted_text", ""),
        source_type=item.get("source_type", "highlight"),
        is_highlighted=item.get("is_highlighted", True),
        page=item.get("page", 1),
        source=item.get("source", "Unknown"),
        similarity_score=final_score,
        color=item.get("color") if item.get("source_type") == "highlight" else None,
        color_hex=item.get("color_hex") if item.get("source_type") == "highlight" else None,
        pdf_hash=item.get("pdf_hash", ""),
        block_type=item.get("block_type"),
        embedding_score=item.get("embedding_score"),
        reranker_score=item.get("reranker_score"),
        reranker_score_raw=item.get("reranker_score_raw"),
        retrieval_query=item.get("retrieval_query"),
    )


def rerank_results(
    query: str,
    items: List[Dict[str, Any]],
    top_k: int,
    min_raw_score: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """
    Reordenar resultados usando cross-encoder reranker.

    El score final de ordenación es siempre el del reranker.
    """
    if not items:
        return []

    reranker = get_reranker()
    texts = [item.get("text", "") or item.get("highlighted_text", "") for item in items]
    pairs = [[query, text] for text in texts]
    raw_scores = reranker.predict(pairs)
    raw_scores_list = [float(score) for score in raw_scores]

    reranked: List[Dict[str, Any]] = []
    for item, score_raw in zip(items, raw_scores_list):
        if min_raw_score is not None and score_raw < min_raw_score:
            continue

        ranked_item = dict(item)
        ranked_item["reranker_score_raw"] = score_raw
        ranked_item["reranker_score"] = _sigmoid(score_raw)
        reranked.append(ranked_item)

    if raw_scores_list:
        logger.info(
            "[search] Reranker raw scores: max=%.4f min=%.4f kept=%d/%d threshold=%s",
            max(raw_scores_list),
            min(raw_scores_list),
            len(reranked),
            len(raw_scores_list),
            min_raw_score,
        )

    reranked.sort(key=lambda item: item.get("reranker_score_raw", float("-inf")), reverse=True)
    return reranked[:top_k]


def split_embeddings_by_source_type() -> Tuple[List[int], List[int]]:
    """Obtener índices de highlights y blocks dentro de la matriz de embeddings."""
    cache_path_json = os.path.join(GENERATED_DIR, "highlights_metadata.json")
    if not os.path.exists(cache_path_json):
        return [], []

    with open(cache_path_json, "r", encoding="utf-8") as file:
        metadata = json.load(file)

    highlight_indices: List[int] = []
    block_indices: List[int] = []
    for idx, item in enumerate(metadata.get("highlights", [])):
        if item.get("source_type") == "block":
            block_indices.append(idx)
        else:
            highlight_indices.append(idx)
    return highlight_indices, block_indices


def ensure_blocks_indexed_for_scope(pdf_hashes: set[str]) -> None:
    """Backfill blocks para hashes concretos cuando el índice aún no existe."""
    if not pdf_hashes:
        return

    indexed_hashes = block_service.get_indexed_pdf_hashes()
    missing_hashes = sorted(pdf_hash for pdf_hash in pdf_hashes if pdf_hash not in indexed_hashes)
    if not missing_hashes:
        return

    logger.info("[search] Backfilling blocks for %d scoped PDFs", len(missing_hashes))
    block_service.process_all_pending(missing_hashes)


def align_block_items_with_embeddings(
    blocks: List[Dict[str, Any]],
    block_embeddings: np.ndarray,
) -> Tuple[List[Dict[str, Any]], np.ndarray]:
    """Mantener alineados items y embeddings tras filtrar blocks débiles."""
    if block_embeddings.shape[0] == 0 or not blocks:
        return [], np.array([]).reshape(0, 1024)

    pair_count = min(len(blocks), block_embeddings.shape[0])
    if len(blocks) != block_embeddings.shape[0]:
        logger.warning(
            "[search] Desalineación blocks/embeddings: %d blocks, %d embeddings",
            len(blocks),
            block_embeddings.shape[0],
        )

    filtered_items: List[Dict[str, Any]] = []
    filtered_embeddings: List[np.ndarray] = []
    for idx in range(pair_count):
        block = blocks[idx]
        if not is_useful_block_candidate(block):
            continue
        filtered_items.append(block)
        filtered_embeddings.append(block_embeddings[idx])

    if not filtered_embeddings:
        return [], np.array([]).reshape(0, 1024)

    return filtered_items, np.vstack(filtered_embeddings)


@router.get(
    "/api/search",
    response_model=UnifiedSearchResponse,
    tags=["Search"],
    summary="Búsqueda unificada en contenido completo (blocks + highlights)",
    description="""
    Búsqueda semántica en TODO el contenido de los PDFs:
    - Highlights subrayados por el usuario
    - Blocks de texto extraídos del contenido completo

    Los resultados se devuelven separados en dos secciones para permitir
    una UI diferenciada.
    """,
)
async def unified_search(
    q: str = Query(..., min_length=1, description="Texto de búsqueda"),
    limit: int = Query(10, ge=1, le=100, description="Máximo de resultados por tipo"),
    threshold: float = Query(DEFAULT_THRESHOLD_EMBED, ge=0.0, le=1.0, description="Umbral de similitud mínimo"),
    pdf_hashes: Optional[str] = Query(None, description="Lista CSV de pdf_hash para limitar el scope"),
    scope_keys: Optional[str] = Query(None, description="Lista CSV de scope_keys para limitar el scope"),
    content_only: bool = Query(False, description="Si es true, solo devuelve blocks de contenido"),
):
    """
    Búsqueda unificada en highlights y blocks de contenido completo.

    Para blocks:
    - retrieval amplio por embeddings
    - reranker obligatorio
    - threshold final por reranker
    """
    start_time = time.perf_counter()

    logger.info(
        "[search] Búsqueda: q='%s' limit=%d threshold=%.2f",
        q,
        limit,
        threshold,
    )

    scoped_pdf_hashes = {
        value.strip() for value in (pdf_hashes or "").split(",") if value.strip()
    }
    resolved_scope_keys = parse_scope_keys_param(scope_keys)
    scope_filters = search_scope_service.resolve_scope_filters(resolved_scope_keys)
    if scope_filters["pdf_hashes"]:
        scoped_pdf_hashes.update(scope_filters["pdf_hashes"])

    highlights = load_api_highlights(allow_cached=True)
    blocks = load_blocks_from_cache()
    embeddings = load_embeddings_matrix()

    if embeddings is None or len(embeddings) == 0:
        logger.warning("[search] No hay embeddings disponibles")
        return UnifiedSearchResponse(
            results={"highlights": [], "blocks": []},
            highlights_count=0,
            blocks_count=0,
            total=0,
            query_time_ms=int((time.perf_counter() - start_time) * 1000),
            filters_applied={"query": q, "limit": limit, "threshold": threshold},
        )

    highlight_indices, block_indices = split_embeddings_by_source_type()
    block_embeddings = embeddings[block_indices] if block_indices else np.array([]).reshape(0, 1024)

    highlight_results: List[Dict[str, Any]] = []
    if not content_only:
        highlight_embeddings = (
            embeddings[highlight_indices] if highlight_indices else np.array([]).reshape(0, 1024)
        )
        # Mantener el pipeline actual de highlights sin cambiar ranking en esta iteración.
        highlight_items = highlights[: highlight_embeddings.shape[0]] if highlight_embeddings.shape[0] > 0 else []
        if scoped_pdf_hashes and highlight_items:
            scoped_pairs = [
                (item, highlight_embeddings[idx])
                for idx, item in enumerate(highlight_items)
                if str(item.get("pdf_hash") or "").strip() in scoped_pdf_hashes
            ]
            highlight_items = [item for item, _embedding in scoped_pairs]
            highlight_embeddings = (
                np.vstack([embedding for _item, embedding in scoped_pairs])
                if scoped_pairs else np.array([]).reshape(0, 1024)
            )
        highlight_results = retrieve_candidates_with_embeddings(
            [q],
            highlight_items,
            highlight_embeddings,
            limit=max(limit * 2, limit),
            min_score=threshold,
        )

    block_items, block_embeddings = align_block_items_with_embeddings(blocks, block_embeddings)
    if scoped_pdf_hashes and block_items:
        scoped_items: List[Dict[str, Any]] = []
        scoped_embeddings: List[np.ndarray] = []
        for idx, item in enumerate(block_items):
            if str(item.get("pdf_hash") or "").strip() not in scoped_pdf_hashes:
                continue
            scoped_items.append(item)
            scoped_embeddings.append(block_embeddings[idx])
        block_items = scoped_items
        block_embeddings = (
            np.vstack(scoped_embeddings) if scoped_embeddings else np.array([]).reshape(0, 1024)
        )
    block_queries = expand_query_for_blocks(q)
    block_retrieval_limit = min(max(BLOCKS_RETRIEVAL_TOP_K, limit), len(block_items)) if block_items else 0
    block_results: List[Dict[str, Any]] = []
    if block_items and block_embeddings.shape[0] > 0 and block_retrieval_limit > 0:
        block_results = retrieve_candidates_with_embeddings(
            block_queries,
            block_items,
            block_embeddings,
            limit=block_retrieval_limit,
            min_score=None,
        )
        for block in block_results:
            enrich_block_with_source(block)

    logger.info(
        "[search] Aplicando reranker a %d highlights y %d blocks",
        len(highlight_results),
        len(block_results),
    )

    reranked_highlights = rerank_results(q, highlight_results, top_k=limit)
    reranked_blocks = rerank_results(
        q,
        block_results,
        top_k=min(limit, BLOCKS_FINAL_TOP_K),
        min_raw_score=BLOCKS_RERANK_MIN_SCORE_RAW,
    )

    formatted_highlights = [format_search_result(item) for item in reranked_highlights]
    formatted_blocks = [format_search_result(item) for item in reranked_blocks]
    query_time_ms = int((time.perf_counter() - start_time) * 1000)

    logger.info(
        "[search] Resultados: highlights=%d blocks=%d time=%dms",
        len(formatted_highlights),
        len(formatted_blocks),
        query_time_ms,
    )

    return UnifiedSearchResponse(
        results={
            "highlights": formatted_highlights,
            "blocks": formatted_blocks,
        },
        highlights_count=len(formatted_highlights),
        blocks_count=len(formatted_blocks),
        total=len(formatted_highlights) + len(formatted_blocks),
        query_time_ms=query_time_ms,
        filters_applied={
            "query": q,
            "limit": limit,
            "highlight_embedding_threshold": threshold,
            "block_retrieval_top_k": BLOCKS_RETRIEVAL_TOP_K,
            "block_final_top_k": BLOCKS_FINAL_TOP_K,
            "block_rerank_min_score_raw": BLOCKS_RERANK_MIN_SCORE_RAW,
            "block_query_expansions": block_queries,
            "content_only": content_only,
            "pdf_hashes": sorted(scoped_pdf_hashes),
            "scope_keys": resolved_scope_keys,
        },
    )
