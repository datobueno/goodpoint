import logging
from typing import Optional

from fastapi import APIRouter, Query, status
from fastapi.concurrency import run_in_threadpool

from backend.schemas.api import (
    SemanticEvaluationRequest,
    SemanticEvaluationResponse,
    SemanticIndexStatusResponse,
    SemanticSearchJobStatus,
    SemanticSearchIngestRequest,
    SemanticSearchIngestResponse,
    SemanticSearchRequest,
    SemanticSearchResponse,
    SemanticSearchV2Request,
    SemanticSearchV2Response,
    SemanticSourceExpansionStatusResponse,
    SemanticSourceSummaryIngestResponse,
    SemanticSourceSummaryStatusResponse,
)
from backend.services.semantic_evaluation_service import semantic_evaluation_service
from backend.services.semantic_index_service import semantic_index_service
from backend.services.semantic_search_service import semantic_search_service
from backend.services.semantic_search_v2_service import semantic_search_v2_service
from backend.services.semantic_source_service import semantic_source_service
from backend.services.semantic_source_expansion_service import semantic_source_expansion_service
from backend.services.semantic_source_summary_service import semantic_source_summary_service


logger = logging.getLogger(__name__)
router = APIRouter()


def _resolve_requested_source_hashes(
    source_ids: Optional[list[str]] = None,
    scope_keys: Optional[list[str]] = None,
) -> Optional[list[str]]:
    if not source_ids and not scope_keys:
        return None
    sources = (
        semantic_source_service.list_materialized_sources_for_scope(scope_keys or [], source_ids=source_ids)
        if scope_keys
        else semantic_source_service.list_materialized_sources(source_ids=source_ids)
    )
    source_hashes = [
        str(source.get("pdf_hash") or source.get("source_hash") or "").strip()
        for source in sources
        if str(source.get("pdf_hash") or source.get("source_hash") or "").strip()
    ]
    return source_hashes


@router.post(
    "/api/semantic-search/ingest",
    response_model=SemanticSearchIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Semantic Search"],
    summary="Ingestar o reindexar el corpus semántico del MVP",
)
async def ingest_semantic_search(request: SemanticSearchIngestRequest):
    return semantic_index_service.enqueue_ingest_job(
        request.source_ids,
        request.scope_keys,
        force_rebuild=bool(request.force_rebuild),
    )


@router.get(
    "/api/semantic-search/index/status",
    response_model=SemanticIndexStatusResponse,
    tags=["Semantic Search"],
    summary="Consultar el estado del índice semántico",
)
async def semantic_search_index_status():
    return semantic_index_service.read_index_status()


@router.get(
    "/api/semantic-search/jobs/{job_id}",
    response_model=SemanticSearchJobStatus,
    tags=["Semantic Search"],
    summary="Consultar el estado de un job de ingesta semántica",
)
async def semantic_search_job_status(job_id: str):
    return semantic_index_service.read_job_status(job_id)


@router.post(
    "/api/semantic-search/search",
    response_model=SemanticSearchResponse,
    tags=["Semantic Search"],
    summary="Buscar chunks semánticamente similares",
)
async def semantic_search(request: SemanticSearchRequest):
    return await run_in_threadpool(
        semantic_search_service.search_semantic_chunks,
        request.query,
        top_k=request.top_k,
        scope_keys=request.scope_keys,
        source_ids=request.source_ids,
        include_full_chunk=bool(request.include_full_chunk),
        excerpt_mode=request.excerpt_mode,
        excerpt_max_chars=request.excerpt_max_chars,
        excerpt_count=request.excerpt_count,
        debug_signals=bool(request.debug_signals),
    )


@router.post(
    "/api/semantic-search/evaluate",
    response_model=SemanticEvaluationResponse,
    tags=["Semantic Search"],
    summary="Ejecutar el eval set semántico del backend",
)
async def semantic_search_evaluate(request: SemanticEvaluationRequest):
    return await run_in_threadpool(
        semantic_evaluation_service.run_evaluation,
        eval_set_id=request.eval_set_id,
        top_k=request.top_k,
        include_baseline=bool(request.include_baseline),
    )


@router.post(
    "/api/semantic-search/summaries/ingest",
    response_model=SemanticSourceSummaryIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Semantic Search"],
    summary="Ingestar summaries estructurados por source",
)
async def ingest_semantic_source_summaries(request: SemanticSearchIngestRequest):
    return semantic_source_summary_service.enqueue_ingest_job(
        request.source_ids,
        request.scope_keys,
        force_rebuild=bool(request.force_rebuild),
    )


@router.get(
    "/api/semantic-search/summaries/status",
    response_model=SemanticSourceSummaryStatusResponse,
    tags=["Semantic Search"],
    summary="Consultar el estado del summary index por source",
)
async def semantic_search_summaries_status(
    source_ids: Optional[list[str]] = Query(default=None),
    scope_keys: Optional[list[str]] = Query(default=None),
):
    requested_hashes = _resolve_requested_source_hashes(source_ids=source_ids, scope_keys=scope_keys)
    return semantic_source_summary_service.read_status(requested_hashes)


@router.get(
    "/api/semantic-search/expanded-sources/status",
    response_model=SemanticSourceExpansionStatusResponse,
    tags=["Semantic Search"],
    summary="Consultar el estado de las expansiones por source",
)
async def semantic_search_expanded_sources_status(
    source_ids: Optional[list[str]] = Query(default=None),
    scope_keys: Optional[list[str]] = Query(default=None),
):
    requested_hashes = _resolve_requested_source_hashes(source_ids=source_ids, scope_keys=scope_keys)
    return semantic_source_expansion_service.read_status(requested_hashes)


@router.post(
    "/api/semantic-search/v2/search",
    response_model=SemanticSearchV2Response,
    tags=["Semantic Search"],
    summary="Buscar primero sobre summaries y expandir sources matcheados bajo demanda",
)
async def semantic_search_v2(request: SemanticSearchV2Request):
    return await run_in_threadpool(
        semantic_search_v2_service.search,
        request.query,
        scope_keys=request.scope_keys,
        source_ids=request.source_ids,
        source_top_k=request.source_top_k,
        top_k=request.top_k,
        excerpt_count=request.excerpt_count,
        excerpt_max_chars=request.excerpt_max_chars,
    )
