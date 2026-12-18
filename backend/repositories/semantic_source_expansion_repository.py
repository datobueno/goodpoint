from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

from backend.core.config import (
    SEMANTIC_SEARCH_EMBEDDING_DIMENSION,
    SEMANTIC_SEARCH_EMBEDDING_MODEL,
    SEMANTIC_SEARCH_WINDOWING_VERSION,
    SEMANTIC_SOURCE_EXPANSION_VERSION,
)
from backend.core.paths import SEMANTIC_SEARCH_DIR
from backend.repositories.workspace_state import save_json_atomic


EXPANDED_SOURCES_DIR = SEMANTIC_SEARCH_DIR / "expanded_sources"


def _source_slug(source_hash: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._-]+", "_", str(source_hash or "").strip())
    return normalized or "unknown_source"


def get_expanded_source_dir(source_hash: str) -> Path:
    return EXPANDED_SOURCES_DIR / _source_slug(source_hash)


def _ensure_dir(source_hash: str) -> None:
    get_expanded_source_dir(source_hash).mkdir(parents=True, exist_ok=True)


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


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


def _source_file(source_hash: str, filename: str) -> Path:
    return get_expanded_source_dir(source_hash) / filename


def build_empty_expansion_manifest(source_hash: str) -> Dict[str, Any]:
    return {
        "source_hash": str(source_hash or "").strip(),
        "source_id": "",
        "source_title": "",
        "ready": False,
        "expansion_version": SEMANTIC_SOURCE_EXPANSION_VERSION,
        "embedding_model_version": SEMANTIC_SEARCH_EMBEDDING_MODEL,
        "windowing_version": SEMANTIC_SEARCH_WINDOWING_VERSION,
        "chunk_count": 0,
        "window_count": 0,
        "last_build_at": None,
        "updated_at": None,
    }


def load_expanded_source_manifest(source_hash: str) -> Dict[str, Any]:
    manifest = _load_json(
        _source_file(source_hash, "manifest.json"),
        build_empty_expansion_manifest(source_hash),
    )
    if not isinstance(manifest, dict):
        return build_empty_expansion_manifest(source_hash)
    base = build_empty_expansion_manifest(source_hash)
    base.update(manifest)
    return base


def load_expanded_source_chunks(source_hash: str) -> List[Dict[str, Any]]:
    chunks = _load_json(_source_file(source_hash, "chunks.json"), [])
    if not isinstance(chunks, list):
        return []
    return [dict(chunk) for chunk in chunks if isinstance(chunk, dict)]


def load_expanded_source_windows(source_hash: str) -> List[Dict[str, Any]]:
    windows = _load_json(_source_file(source_hash, "windows.json"), [])
    if not isinstance(windows, list):
        return []
    return [dict(window) for window in windows if isinstance(window, dict)]


def load_expanded_source_records(source_hash: str) -> List[Dict[str, Any]]:
    records = _load_json(_source_file(source_hash, "embedding_records.json"), [])
    if not isinstance(records, list):
        return []
    return [dict(record) for record in records if isinstance(record, dict)]


def load_expanded_source_embeddings(source_hash: str) -> np.ndarray:
    path = _source_file(source_hash, "embeddings.npy")
    if not path.exists():
        return np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
    matrix = np.load(path)
    if matrix.ndim != 2 or matrix.shape[1] != SEMANTIC_SEARCH_EMBEDDING_DIMENSION:
        return np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
    return matrix.astype(np.float32, copy=False)


def load_expanded_source_state(
    source_hash: str,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], np.ndarray]:
    return (
        load_expanded_source_manifest(source_hash),
        load_expanded_source_chunks(source_hash),
        load_expanded_source_windows(source_hash),
        load_expanded_source_records(source_hash),
        load_expanded_source_embeddings(source_hash),
    )


def save_expanded_source_state(
    source_hash: str,
    manifest: Dict[str, Any],
    chunks: List[Dict[str, Any]],
    windows: List[Dict[str, Any]],
    records: List[Dict[str, Any]],
    embeddings: np.ndarray,
) -> None:
    safe_matrix = np.asarray(embeddings, dtype=np.float32)
    if safe_matrix.size == 0:
        safe_matrix = np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
    _ensure_dir(source_hash)
    save_json_atomic(str(_source_file(source_hash, "manifest.json")), manifest, ensure_ascii=False, indent=2)
    save_json_atomic(str(_source_file(source_hash, "chunks.json")), chunks, ensure_ascii=False, indent=2)
    save_json_atomic(str(_source_file(source_hash, "windows.json")), windows, ensure_ascii=False, indent=2)
    save_json_atomic(
        str(_source_file(source_hash, "embedding_records.json")),
        records,
        ensure_ascii=False,
        indent=2,
    )
    _save_numpy_atomic(_source_file(source_hash, "embeddings.npy"), safe_matrix)
