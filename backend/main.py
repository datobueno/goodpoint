from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from backend.core.config import APP_DESCRIPTION, APP_LICENSE_NAME, APP_TITLE, APP_VERSION, build_cors_kwargs
from backend.core.logging import configure_logging
from backend.routers.arxiv import router as arxiv_router
from backend.routers.collections import router as collections_router
from backend.routers.highlights import router as highlights_router
from backend.routers.keyterms import router as keyterms_router
from backend.routers.pdf_processing import router as pdf_processing_router
from backend.routers.search import router as search_router
from backend.routers.source_content import router as source_content_router


configure_logging()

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
app.include_router(pdf_processing_router)
app.include_router(keyterms_router)
app.include_router(source_content_router)
app.include_router(arxiv_router)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
