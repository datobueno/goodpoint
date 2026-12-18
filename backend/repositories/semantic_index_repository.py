from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from backend.core.config import (
    SEMANTIC_SEARCH_CHUNKING_VERSION,
    SEMANTIC_SEARCH_EMBEDDING_DIMENSION,
    SEMANTIC_SEARCH_EMBEDDING_MODEL,
)
from backend.repositories.semantic_corpus_repository import get_semantic_scope_dir
from backend.repositories.workspace_state import save_json_atomic


def _ensure_dir(scope_key: Optional[str] = None) -> None:
    get_semantic_scope_dir(scope_key).mkdir(parents=True, exist_ok=True)


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _scope_file(scope_key: Optional[str], filename: str) -> Path:
    return get_semantic_scope_dir(scope_key) / filename


def _save_numpy_atomic(path: Path, matrix: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".npy", delete=False) as tmp_file:
        tmp_path = tmp_file.name
    try:
        np.save(tmp_path, matrix)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def build_empty_index_manifest() -> Dict[str, Any]:
    return {
        "ready": False,
        "active_index_version": "",
        "corpus_version": "",
        "chunking_version": SEMANTIC_SEARCH_CHUNKING_VERSION,
        "embedding_model_version": SEMANTIC_SEARCH_EMBEDDING_MODEL,
        "chunk_count": 0,
        "source_count": 0,
        "pending_sources": 0,
        "last_build_at": None,
    }


def load_semantic_index_manifest(scope_key: Optional[str] = None) -> Dict[str, Any]:
    manifest = _load_json(_scope_file(scope_key, "index_manifest.json"), build_empty_index_manifest())
    if not isinstance(manifest, dict):
        return build_empty_index_manifest()
    base = build_empty_index_manifest()
    base.update(manifest)
    return base


def save_semantic_index_manifest(manifest: Dict[str, Any], scope_key: Optional[str] = None) -> None:
    _ensure_dir(scope_key)
    save_json_atomic(
        str(_scope_file(scope_key, "index_manifest.json")),
        manifest,
        ensure_ascii=False,
        indent=2,
    )


def load_embedding_records(scope_key: Optional[str] = None) -> List[Dict[str, Any]]:
    records = _load_json(_scope_file(scope_key, "embedding_records.json"), [])
    if not isinstance(records, list):
        return []
    return [dict(record) for record in records if isinstance(record, dict)]


def load_embeddings_matrix(scope_key: Optional[str] = None) -> np.ndarray:
    path = _scope_file(scope_key, "embeddings.npy")
    if not path.exists():
        return np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION)
    matrix = np.load(path)
    if matrix.ndim != 2:
        return np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION)
    if matrix.shape[1] != SEMANTIC_SEARCH_EMBEDDING_DIMENSION:
        return np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION)
    return matrix.astype(np.float32, copy=False)


def load_semantic_embeddings(scope_key: Optional[str] = None) -> Tuple[List[Dict[str, Any]], np.ndarray]:
    return load_embedding_records(scope_key), load_embeddings_matrix(scope_key)


def save_semantic_embeddings(records: List[Dict[str, Any]], matrix: np.ndarray, scope_key: Optional[str] = None) -> None:
    safe_matrix = np.asarray(matrix, dtype=np.float32)
    if safe_matrix.size == 0:
        safe_matrix = np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
    _ensure_dir(scope_key)
    save_json_atomic(
        str(_scope_file(scope_key, "embedding_records.json")),
        records,
        ensure_ascii=False,
        indent=2,
    )
    _save_numpy_atomic(_scope_file(scope_key, "embeddings.npy"), safe_matrix)


def load_window_embedding_records(scope_key: Optional[str] = None) -> List[Dict[str, Any]]:
    records = _load_json(_scope_file(scope_key, "window_embedding_records.json"), [])
    if not isinstance(records, list):
        return []
    return [dict(record) for record in records if isinstance(record, dict)]


def load_window_embeddings_matrix(scope_key: Optional[str] = None) -> np.ndarray:
    path = _scope_file(scope_key, "window_embeddings.npy")
    if not path.exists():
        return np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION)
    matrix = np.load(path)
    if matrix.ndim != 2 or matrix.shape[1] != SEMANTIC_SEARCH_EMBEDDING_DIMENSION:
        return np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION)
    return matrix.astype(np.float32, copy=False)


def load_window_embeddings(scope_key: Optional[str] = None) -> Tuple[List[Dict[str, Any]], np.ndarray]:
    return load_window_embedding_records(scope_key), load_window_embeddings_matrix(scope_key)


def save_window_embeddings(records: List[Dict[str, Any]], matrix: np.ndarray, scope_key: Optional[str] = None) -> None:
    safe_matrix = np.asarray(matrix, dtype=np.float32)
    if safe_matrix.size == 0:
        safe_matrix = np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
    _ensure_dir(scope_key)
    save_json_atomic(
        str(_scope_file(scope_key, "window_embedding_records.json")),
        records,
        ensure_ascii=False,
        indent=2,
    )
    _save_numpy_atomic(_scope_file(scope_key, "window_embeddings.npy"), safe_matrix)


def get_hnsw_index_path(scope_key: Optional[str] = None) -> str:
    _ensure_dir(scope_key)
    return str(_scope_file(scope_key, "hnsw_cosine.index"))
