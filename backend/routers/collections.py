from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from backend.core.errors import http_error
from backend.repositories.workspace_state import (
    load_cluster_assignments,
    load_highlight_clusters,
    load_space_assignments,
    load_spaces,
    save_cluster_assignments,
    save_highlight_clusters,
    save_space_assignments,
    save_spaces,
    utc_iso_timestamp,
)


router = APIRouter()


def dedupe_preserve_order(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


@router.post("/api/clusters")
async def create_cluster(payload: Optional[Dict[str, Any]] = None):
    clusters = load_highlight_clusters()
    name = (payload or {}).get("name")
    if not name:
        name = f"Cluster {len(clusters) + 1}"
    color = (payload or {}).get("color") or "#FFD500"
    existing_ids = {str(cluster.get("id") or "") for cluster in clusters}
    cluster_id = f"cluster_{uuid4().hex[:8]}"

    while cluster_id in existing_ids:
        cluster_id = f"cluster_{uuid4().hex[:8]}"
    cluster = {
        "id": cluster_id,
        "name": str(name).strip() or f"Cluster {len(clusters) + 1}",
        "color": str(color).strip() or "#FFD500",
        "created_at": utc_iso_timestamp(datetime.now(timezone.utc)),
    }
    clusters.append(cluster)
    save_highlight_clusters(clusters)
    return cluster


@router.get("/api/clusters")
async def list_clusters():
    clusters = load_highlight_clusters()
    assignments = load_cluster_assignments()
    counts: Dict[str, int] = {}
    for item in assignments:
        cluster_id = item.get("cluster_id")
        if not cluster_id:
            continue
        counts[cluster_id] = counts.get(cluster_id, 0) + 1
    return {
        "clusters": [
            {
                **cluster,
                "count": counts.get(cluster.get("id"), 0),
            }
            for cluster in clusters
        ]
    }


@router.get("/api/clusters/{cluster_id}")
async def get_cluster(cluster_id: str):
    clusters = load_highlight_clusters()
    cluster = next((item for item in clusters if item.get("id") == cluster_id), None)
    if not cluster:
        raise http_error(404, "CLUSTER_NOT_FOUND", "Cluster no encontrado.")
    assignments = load_cluster_assignments()
    highlight_ids: List[str] = []
    seen = set()
    for item in assignments:
        if item.get("cluster_id") != cluster_id:
            continue
        highlight_id = item.get("highlight_id")
        if not highlight_id or highlight_id in seen:
            continue
        seen.add(highlight_id)
        highlight_ids.append(str(highlight_id))
    return {
        "cluster": cluster,
        "highlight_ids": highlight_ids,
    }


@router.put("/api/clusters/{cluster_id}")
async def update_cluster(cluster_id: str, payload: Optional[Dict[str, Any]] = None):
    clusters = load_highlight_clusters()
    cluster = next((item for item in clusters if item.get("id") == cluster_id), None)
    if not cluster:
        raise http_error(404, "CLUSTER_NOT_FOUND", "Cluster no encontrado.")
    name = (payload or {}).get("name")
    color = (payload or {}).get("color")
    if name is not None:
        trimmed = str(name).strip()
        if trimmed:
            cluster["name"] = trimmed
    if color is not None:
        trimmed = str(color).strip()
        if trimmed:
            cluster["color"] = trimmed
    save_highlight_clusters(clusters)
    return cluster


@router.delete("/api/clusters/{cluster_id}")
async def delete_cluster(cluster_id: str):
    clusters = load_highlight_clusters()
    if not any(item.get("id") == cluster_id for item in clusters):
        raise http_error(404, "CLUSTER_NOT_FOUND", "Cluster no encontrado.")
    clusters = [item for item in clusters if item.get("id") != cluster_id]
    save_highlight_clusters(clusters)
    assignments = load_cluster_assignments()
    before = len(assignments)
    assignments = [item for item in assignments if item.get("cluster_id") != cluster_id]
    save_cluster_assignments(assignments)
    return {
        "deleted": True,
        "removed_assignments": before - len(assignments),
    }


@router.post("/api/clusters/{cluster_id}/highlights")
async def assign_cluster_highlights(cluster_id: str, payload: Optional[Dict[str, Any]] = None):
    clusters = load_highlight_clusters()
    if not any(item.get("id") == cluster_id for item in clusters):
        raise http_error(404, "CLUSTER_NOT_FOUND", "Cluster no encontrado.")
    highlight_ids_raw = (payload or {}).get("highlight_ids", [])
    if not isinstance(highlight_ids_raw, list):
        highlight_ids_raw = []
    highlight_ids = dedupe_preserve_order(
        [str(highlight_id).strip() for highlight_id in highlight_ids_raw if str(highlight_id).strip()]
    )
    if not highlight_ids:
        return {"cluster_id": cluster_id, "moved_count": 0}
    remove = bool((payload or {}).get("remove"))
    assignments = load_cluster_assignments()
    if remove:
        before = len(assignments)
        assignments = [
            item
            for item in assignments
            if not (
                item.get("cluster_id") == cluster_id
                and str(item.get("highlight_id") or "") in highlight_ids
            )
        ]
        save_cluster_assignments(assignments)
        return {"cluster_id": cluster_id, "removed_count": before - len(assignments)}
    assignments = [
        item
        for item in assignments
        if str(item.get("highlight_id") or "") not in highlight_ids
    ]
    for highlight_id in highlight_ids:
        assignments.append({"cluster_id": cluster_id, "highlight_id": highlight_id})
    save_cluster_assignments(assignments)
    return {"cluster_id": cluster_id, "moved_count": len(highlight_ids)}


@router.post("/api/spaces")
async def create_space(payload: Optional[Dict[str, Any]] = None):
    spaces = load_spaces()
    name = (payload or {}).get("name")
    if not name:
        name = f"Space {len(spaces) + 1}"
    space = {
        "id": f"space_{len(spaces) + 1}",
        "name": name,
        "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }
    spaces.append(space)
    save_spaces(spaces)
    return space


@router.post("/api/spaces/{space_id}/highlights")
async def assign_highlights(space_id: str, payload: Optional[Dict[str, Any]] = None):
    spaces = load_spaces()
    if not any(space.get("id") == space_id for space in spaces):
        raise HTTPException(status_code=404, detail="Space not found")
    highlight_ids = (payload or {}).get("highlight_ids", [])
    assignments = load_space_assignments()
    for highlight_id in highlight_ids:
        assignments.append({"space_id": space_id, "highlight_id": highlight_id})
    save_space_assignments(assignments)
    return {"space_id": space_id, "moved_count": len(highlight_ids)}


@router.get("/api/spaces/{space_id}/highlights")
async def list_space_highlights(space_id: str):
    spaces = load_spaces()
    if not any(space.get("id") == space_id for space in spaces):
        raise HTTPException(status_code=404, detail="Space not found")
    assignments = load_space_assignments()
    highlight_ids: List[str] = []
    seen = set()
    for item in assignments:
        if item.get("space_id") != space_id:
            continue
        highlight_id = item.get("highlight_id")
        if not highlight_id or highlight_id in seen:
            continue
        seen.add(highlight_id)
        highlight_ids.append(str(highlight_id))
    return {"space_id": space_id, "highlight_ids": highlight_ids}


@router.get("/api/spaces")
async def list_spaces():
    spaces = load_spaces()
    assignments = load_space_assignments()
    counts: Dict[str, int] = {}
    for item in assignments:
        space_id = item.get("space_id")
        if not space_id:
            continue
        counts[space_id] = counts.get(space_id, 0) + 1
    return {
        "spaces": [
            {
                **space,
                "count": counts.get(space.get("id"), 0),
            }
            for space in spaces
        ]
    }
