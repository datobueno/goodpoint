from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.core.errors import http_error
from backend.schemas.api import (
    DocumentOutlineResponse,
    ZoteroCollectionHighlightsResponse,
    ZoteroItemMetadataResponse,
    ZoteroMaterializeResponse,
    ZoteroStatusResponse,
    ZoteroSyncResponse,
    ZoteroTreeResponse,
)
from backend.services.semantic_index_service import semantic_index_service
from backend.services.semantic_source_summary_service import semantic_source_summary_service
from backend.services.zotero_api import ZoteroApiError
from backend.services.zotero_connection_service import zotero_connection_service
from backend.services.document_outline_service import document_outline_service
from backend.services.zotero_pdf_ingestion_service import zotero_pdf_ingestion_service
from backend.services.zotero_sync_service import zotero_sync_service
from backend.services.zotero_tree_service import zotero_tree_service


router = APIRouter()


def _raise_zotero_http_error(exc: ZoteroApiError):
    raise http_error(exc.status_code, exc.code, exc.message) from exc


@router.get("/api/zotero/status", response_model=ZoteroStatusResponse, tags=["Zotero"])
async def get_zotero_status():
    status = await run_in_threadpool(zotero_connection_service.get_status)
    return ZoteroStatusResponse(**status)


@router.post("/api/zotero/sync", response_model=ZoteroSyncResponse, tags=["Zotero"])
async def sync_zotero_library():
    try:
        result = await run_in_threadpool(zotero_sync_service.sync_library)
        return ZoteroSyncResponse(**result)
    except ZoteroApiError as exc:
        _raise_zotero_http_error(exc)


@router.get("/api/zotero/tree", response_model=ZoteroTreeResponse, tags=["Zotero"])
async def get_zotero_tree():
    tree = await run_in_threadpool(zotero_tree_service.get_tree)
    return ZoteroTreeResponse(**tree)


@router.post("/api/zotero/collections/refresh", response_model=ZoteroTreeResponse, tags=["Zotero"])
async def refresh_zotero_collections():
    try:
        await run_in_threadpool(zotero_sync_service.refresh_collections)
        tree = await run_in_threadpool(zotero_tree_service.get_tree)
        return ZoteroTreeResponse(**tree)
    except ZoteroApiError as exc:
        _raise_zotero_http_error(exc)


@router.post(
    "/api/zotero/collections/{collection_key}/highlights",
    response_model=ZoteroCollectionHighlightsResponse,
    tags=["Zotero"],
)
async def load_zotero_collection_highlights(collection_key: str):
    try:
        result = await run_in_threadpool(
            zotero_pdf_ingestion_service.load_collection_highlights,
            collection_key,
        )
        semantic_index_service.enqueue_ingest_job()
        semantic_source_summary_service.enqueue_ingest_job()
        return result
    except ZoteroApiError as exc:
        _raise_zotero_http_error(exc)


@router.get(
    "/api/zotero/collections/{collection_key}/outline",
    response_model=DocumentOutlineResponse,
    tags=["Zotero"],
)
async def get_zotero_collection_outline(collection_key: str):
    try:
        result = await run_in_threadpool(
            document_outline_service.get_zotero_collection_outline_response,
            collection_key,
        )
        return result
    except ZoteroApiError as exc:
        _raise_zotero_http_error(exc)


@router.post(
    "/api/zotero/items/{item_key}/materialize",
    response_model=ZoteroMaterializeResponse,
    tags=["Zotero"],
)
async def materialize_zotero_item(item_key: str):
    try:
        result = await run_in_threadpool(
            zotero_pdf_ingestion_service.materialize_item,
            item_key,
        )
        semantic_index_service.enqueue_ingest_job()
        semantic_source_summary_service.enqueue_ingest_job()
        return result
    except ZoteroApiError as exc:
        _raise_zotero_http_error(exc)


@router.get(
    "/api/zotero/items/{item_key}/metadata",
    response_model=ZoteroItemMetadataResponse,
    tags=["Zotero"],
)
async def get_zotero_item_metadata(item_key: str):
    try:
        result = await run_in_threadpool(
            zotero_pdf_ingestion_service.get_item_metadata,
            item_key,
        )
        return result
    except ZoteroApiError as exc:
        _raise_zotero_http_error(exc)
