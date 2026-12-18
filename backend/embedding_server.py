"""Standalone embedding microserver.

Loads the ONNX-quantized embedding model via fastembed once at startup and
exposes a /encode endpoint. Running as a separate process means the model
stays warm even when the main FastAPI app reloads due to code changes.

Usage:
    python backend/embedding_server.py
    # or via start_backend.sh (started automatically)
"""

import logging
import os
import sys
from contextlib import asynccontextmanager
from typing import List

import numpy as np
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

HOST = os.getenv("EMBEDDING_SERVER_HOST", "127.0.0.1")
PORT = int(os.getenv("EMBEDDING_SERVER_PORT", "8001"))
MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "intfloat/multilingual-e5-large")
_ONNX_PROVIDERS = ["CPUExecutionProvider"]
_FASTEMBED_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "512"))

_model = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _model
    logger.info(
        "[embedding-server] Loading %s via fastembed (providers=%s, batch=%d) …",
        MODEL_NAME, _ONNX_PROVIDERS, _FASTEMBED_BATCH_SIZE,
    )
    try:
        from fastembed import TextEmbedding
        _model = TextEmbedding(MODEL_NAME, providers=_ONNX_PROVIDERS)
        list(_model.embed(["warmup"], batch_size=1))
        logger.info("[embedding-server] Model ready on port %d", PORT)
    except Exception:
        logger.exception("[embedding-server] Failed to load model")
        sys.exit(1)
    yield


app = FastAPI(lifespan=lifespan)


class EncodeRequest(BaseModel):
    texts: List[str]


class EncodeResponse(BaseModel):
    embeddings: List[List[float]]
    dim: int


@app.post("/encode", response_model=EncodeResponse)
def encode(req: EncodeRequest):
    if _model is None:
        raise HTTPException(503, "Model not loaded yet")
    if not req.texts:
        return EncodeResponse(embeddings=[], dim=0)
    vectors = list(_model.embed(req.texts, batch_size=_FASTEMBED_BATCH_SIZE))
    matrix = np.vstack(vectors).astype(np.float32)
    return EncodeResponse(embeddings=matrix.tolist(), dim=int(matrix.shape[1]))


@app.get("/health")
def health():
    return {"ok": _model is not None, "model": MODEL_NAME}


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
