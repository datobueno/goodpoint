from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from backend.core.paths import SEMANTIC_SEARCH_DIR
from backend.repositories.workspace_state import save_json_atomic


EVAL_SETS_DIR = SEMANTIC_SEARCH_DIR / "eval_sets"
EVAL_RUNS_DIR = SEMANTIC_SEARCH_DIR / "evaluation_runs"


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_eval_set_path(eval_set_id: str) -> Path:
    return EVAL_SETS_DIR / f"{eval_set_id}.json"


def load_semantic_eval_set(eval_set_id: str) -> Dict[str, Any]:
    path = get_eval_set_path(eval_set_id)
    data = _load_json(path, None)
    if not isinstance(data, dict):
        return {}
    return data


def save_semantic_evaluation_run(report: Dict[str, Any]) -> Path:
    EVAL_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    run_id = str(report.get("run_id") or "").strip() or "run"
    path = EVAL_RUNS_DIR / f"{run_id}.json"
    save_json_atomic(str(path), report, ensure_ascii=False, indent=2)
    return path
