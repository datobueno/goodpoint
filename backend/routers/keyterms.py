import json
import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, ValidationError

from backend.core.config import KEYTERMS_STATE_PATH
from backend.core.errors import http_error


router = APIRouter()


class KeyTermSavePayload(BaseModel):
    description: Optional[str] = Field(None, max_length=5000)
    highlights: Optional[List[Dict[str, Any]]] = None


def load_keyterms_state() -> Dict[str, Any]:
    if not os.path.isfile(KEYTERMS_STATE_PATH):
        return {}
    try:
        with open(KEYTERMS_STATE_PATH, "r", encoding="utf-8") as file:
            return json.load(file)
    except Exception:
        return {}


def save_keyterms_state(data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(KEYTERMS_STATE_PATH), exist_ok=True)
    try:
        with open(KEYTERMS_STATE_PATH, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
    except Exception as exc:
        raise http_error(500, "STATE_PERSIST_ERROR", f"No se pudo guardar el estado de terminos: {exc}") from exc


@router.put("/api/keyterms/{term_id}")
async def save_keyterm(term_id: str, payload: Request):
    try:
        body = await payload.json()
        data = KeyTermSavePayload(**body)
    except ValidationError as exc:
        raise http_error(400, "INVALID_INPUT", exc.errors().__str__()) from exc
    except Exception:
        raise http_error(400, "INVALID_INPUT", "Cuerpo JSON inválido.")

    state = load_keyterms_state()
    entry = state.get(term_id, {})
    if data.description is not None:
        entry["description"] = data.description
    if data.highlights is not None:
        entry["highlights"] = data.highlights
    entry["updated_at"] = entry.get("updated_at") or ""
    state[term_id] = entry
    save_keyterms_state(state)
    return {"id": term_id, "description": entry.get("description", ""), "highlights": entry.get("highlights", [])}
