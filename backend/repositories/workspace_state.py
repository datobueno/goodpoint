import json
import os
import tempfile
from datetime import datetime
from typing import Any, Optional

from backend.core.paths import GENERATED_DIR
GENERATED_JSON_PATH = str(GENERATED_DIR / "highlights.json")
SPACES_PATH = str(GENERATED_DIR / "spaces.json")
ASSIGNMENTS_PATH = str(GENERATED_DIR / "space_assignments.json")
CLUSTERS_PATH = str(GENERATED_DIR / "highlight_clusters.json")
CLUSTER_ASSIGNMENTS_PATH = str(GENERATED_DIR / "cluster_assignments.json")


def load_json(path: str, default: Any):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(default, f)
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def save_json_atomic(path: str, data: Any, ensure_ascii: bool = False, indent: Optional[int] = None) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=ensure_ascii, indent=indent)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def load_spaces():
    return load_json(SPACES_PATH, [])


def save_spaces(spaces) -> None:
    save_json(SPACES_PATH, spaces)


def load_space_assignments():
    return load_json(ASSIGNMENTS_PATH, [])


def save_space_assignments(assignments) -> None:
    save_json(ASSIGNMENTS_PATH, assignments)


def load_highlight_clusters():
    return load_json(CLUSTERS_PATH, [])


def save_highlight_clusters(clusters) -> None:
    save_json(CLUSTERS_PATH, clusters)


def load_cluster_assignments():
    return load_json(CLUSTER_ASSIGNMENTS_PATH, [])


def save_cluster_assignments(assignments) -> None:
    save_json(CLUSTER_ASSIGNMENTS_PATH, assignments)


def utc_iso_timestamp(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat().replace("+00:00", "Z")
