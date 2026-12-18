from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from backend.core import runtime
from backend.core.config import APP_DESCRIPTION, APP_LICENSE_NAME, APP_TITLE, APP_VERSION, build_cors_kwargs
from backend.core.logging import configure_logging
from backend.routers.arxiv import router as arxiv_router
from backend.routers.collections import router as collections_router
from backend.routers.highlights import router as highlights_router
from backend.routers.keyterms import router as keyterms_router
from backend.routers.pdf_processing import router as pdf_processing_router
from backend.routers.search import router as search_router
from backend.routers.search_full import router as search_full_router
from backend.routers.semantic_search import router as semantic_search_router
from backend.routers.source_content import router as source_content_router
from backend.routers.zotero import router as zotero_router
from backend.services.embedding_service import get_embedding_service
from backend.services.semantic_index_service import semantic_index_service
from backend.services.semantic_source_summary_service import semantic_source_summary_service
from backend.services.zotero_connection_service import schedule_zotero_connection_initialization


configure_logging()

# Check if there are existing highlights to set HAS_PROCESSED_PDFS flag
try:
    import os
    import json
    from backend.core.paths import GENERATED_DIR
    highlights_path = os.path.join(GENERATED_DIR, "highlights.json")
    if os.path.exists(highlights_path):
        with open(highlights_path, 'r') as f:
            highlights = json.load(f)
            if isinstance(highlights, list) and len(highlights) > 0:
                runtime.HAS_PROCESSED_PDFS = True
                print(f"[startup] Loaded {len(highlights)} highlights from {highlights_path}")
except Exception as exc:
    print(f"[startup] Could not load highlights: {exc}")

app = FastAPI(
    title=APP_TITLE,
    description=APP_DESCRIPTION,
    version=APP_VERSION,
    license_info={"name": APP_LICENSE_NAME},
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(CORSMiddleware, **build_cors_kwargs())

app.include_router(collections_router)
app.include_router(highlights_router)
app.include_router(search_router)
app.include_router(search_full_router)
app.include_router(semantic_search_router)
app.include_router(pdf_processing_router)
app.include_router(keyterms_router)
app.include_router(source_content_router)
app.include_router(arxiv_router)
app.include_router(zotero_router)


@app.on_event("startup")
async def startup_event():
    schedule_zotero_connection_initialization()
    # Keep startup responsive; models can warm in the background.
    get_embedding_service().schedule_preload(True)
    if runtime.HAS_PROCESSED_PDFS:
        semantic_index_service.enqueue_ingest_job()
        semantic_source_summary_service.enqueue_ingest_job()


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
