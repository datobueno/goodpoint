from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.core.config import (
    SEMANTIC_SEARCH_CHUNKING_VERSION,
    SEMANTIC_SEARCH_WINDOWING_VERSION,
)
from backend.core.paths import SEMANTIC_SEARCH_DIR, SEMANTIC_SEARCH_FOLDERS_DIR
from backend.repositories.workspace_state import save_json_atomic


FOLDER_REGISTRY_PATH = SEMANTIC_SEARCH_DIR / "folder_registry.json"


def _scope_slug(scope_key: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._-]+", "_", str(scope_key or "").strip())
    return normalized or "unknown_scope"


def get_semantic_scope_dir(scope_key: Optional[str] = None) -> Path:
    if not scope_key:
        return SEMANTIC_SEARCH_DIR
    return SEMANTIC_SEARCH_FOLDERS_DIR / _scope_slug(scope_key)


def _ensure_dir(scope_key: Optional[str] = None) -> None:
    get_semantic_scope_dir(scope_key).mkdir(parents=True, exist_ok=True)


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _scope_file(scope_key: Optional[str], filename: str) -> Path:
    return get_semantic_scope_dir(scope_key) / filename


def build_empty_corpus_manifest() -> Dict[str, Any]:
    return {
        "corpus_version": "",
        "chunking_version": SEMANTIC_SEARCH_CHUNKING_VERSION,
        "windowing_version": SEMANTIC_SEARCH_WINDOWING_VERSION,
        "source_count": 0,
        "chunk_count": 0,
        "window_count": 0,
        "sources": [],
        "updated_at": None,
    }


def build_empty_folder_registry() -> Dict[str, Any]:
    return {
        "updated_at": None,
        "folders": {},
    }


def load_semantic_folder_registry() -> Dict[str, Any]:
    registry = _load_json(FOLDER_REGISTRY_PATH, build_empty_folder_registry())
    if not isinstance(registry, dict):
        return build_empty_folder_registry()
    base = build_empty_folder_registry()
    base.update(registry)
    folders = base.get("folders")
    if not isinstance(folders, dict):
        base["folders"] = {}
    return base


def save_semantic_folder_registry(registry: Dict[str, Any]) -> None:
    SEMANTIC_SEARCH_DIR.mkdir(parents=True, exist_ok=True)
    save_json_atomic(str(FOLDER_REGISTRY_PATH), registry, ensure_ascii=False, indent=2)


def load_semantic_corpus_manifest(scope_key: Optional[str] = None) -> Dict[str, Any]:
    manifest = _load_json(_scope_file(scope_key, "corpus_manifest.json"), build_empty_corpus_manifest())
    if not isinstance(manifest, dict):
        return build_empty_corpus_manifest()
    base = build_empty_corpus_manifest()
    base.update(manifest)
    if not isinstance(base.get("sources"), list):
        base["sources"] = []
    return base


def load_semantic_chunks(scope_key: Optional[str] = None) -> List[Dict[str, Any]]:
    chunks = _load_json(_scope_file(scope_key, "chunks.json"), [])
    if not isinstance(chunks, list):
        return []
    return [dict(chunk) for chunk in chunks if isinstance(chunk, dict)]


def load_semantic_windows(scope_key: Optional[str] = None) -> List[Dict[str, Any]]:
    windows = _load_json(_scope_file(scope_key, "windows.json"), [])
    if not isinstance(windows, list):
        return []
    return [dict(window) for window in windows if isinstance(window, dict)]


def save_semantic_corpus(
    manifest: Dict[str, Any],
    chunks: List[Dict[str, Any]],
    windows: List[Dict[str, Any]],
    scope_key: Optional[str] = None,
) -> None:
    _ensure_dir(scope_key)
    save_json_atomic(
        str(_scope_file(scope_key, "corpus_manifest.json")),
        manifest,
        ensure_ascii=False,
        indent=2,
    )
    save_json_atomic(
        str(_scope_file(scope_key, "chunks.json")),
        chunks,
        ensure_ascii=False,
        indent=2,
    )
    save_json_atomic(
        str(_scope_file(scope_key, "windows.json")),
        windows,
        ensure_ascii=False,
        indent=2,
    )


def load_semantic_corpus(scope_key: Optional[str] = None) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    return (
        load_semantic_corpus_manifest(scope_key),
        load_semantic_chunks(scope_key),
        load_semantic_windows(scope_key),
    )
