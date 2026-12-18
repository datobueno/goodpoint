from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

from backend.core.config import (
    SEMANTIC_SEARCH_EMBEDDING_DIMENSION,
    SEMANTIC_SEARCH_EMBEDDING_MODEL,
    SEMANTIC_SOURCE_SUMMARY_VERSION,
)
from backend.core.paths import SEMANTIC_SEARCH_DIR
from backend.repositories.workspace_state import save_json_atomic


SUMMARY_DIR = SEMANTIC_SEARCH_DIR / "source_summaries"
SUMMARY_MANIFEST_PATH = SUMMARY_DIR / "summary_manifest.json"
SUMMARY_RECORDS_PATH = SUMMARY_DIR / "summary_records.json"
SUMMARY_EMBEDDINGS_PATH = SUMMARY_DIR / "summary_embeddings.npy"


def _ensure_dir() -> None:
    SUMMARY_DIR.mkdir(parents=True, exist_ok=True)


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


def build_empty_summary_manifest() -> Dict[str, Any]:
    return {
        "summary_version": SEMANTIC_SOURCE_SUMMARY_VERSION,
        "embedding_model_version": SEMANTIC_SEARCH_EMBEDDING_MODEL,
        "source_count": 0,
        "ready_source_count": 0,
        "last_build_at": None,
        "updated_at": None,
    }


def load_summary_manifest() -> Dict[str, Any]:
    manifest = _load_json(SUMMARY_MANIFEST_PATH, build_empty_summary_manifest())
    if not isinstance(manifest, dict):
        return build_empty_summary_manifest()
    base = build_empty_summary_manifest()
    base.update(manifest)
    return base


def save_summary_manifest(manifest: Dict[str, Any]) -> None:
    _ensure_dir()
    save_json_atomic(str(SUMMARY_MANIFEST_PATH), manifest, ensure_ascii=False, indent=2)


def load_summary_records() -> List[Dict[str, Any]]:
    records = _load_json(SUMMARY_RECORDS_PATH, [])
    if not isinstance(records, list):
        return []
    return [dict(record) for record in records if isinstance(record, dict)]


def load_summary_embeddings() -> np.ndarray:
    if not SUMMARY_EMBEDDINGS_PATH.exists():
        return np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
    matrix = np.load(SUMMARY_EMBEDDINGS_PATH)
    if matrix.ndim != 2 or matrix.shape[1] != SEMANTIC_SEARCH_EMBEDDING_DIMENSION:
        return np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
    return matrix.astype(np.float32, copy=False)


def load_source_summaries() -> Tuple[Dict[str, Any], List[Dict[str, Any]], np.ndarray]:
    return load_summary_manifest(), load_summary_records(), load_summary_embeddings()


def save_source_summaries(
    manifest: Dict[str, Any],
    records: List[Dict[str, Any]],
    embeddings: np.ndarray,
) -> None:
    safe_matrix = np.asarray(embeddings, dtype=np.float32)
    if safe_matrix.size == 0:
        safe_matrix = np.array([]).reshape(0, SEMANTIC_SEARCH_EMBEDDING_DIMENSION).astype(np.float32)
    _ensure_dir()
    save_json_atomic(str(SUMMARY_MANIFEST_PATH), manifest, ensure_ascii=False, indent=2)
    save_json_atomic(str(SUMMARY_RECORDS_PATH), records, ensure_ascii=False, indent=2)
    _save_numpy_atomic(SUMMARY_EMBEDDINGS_PATH, safe_matrix)
