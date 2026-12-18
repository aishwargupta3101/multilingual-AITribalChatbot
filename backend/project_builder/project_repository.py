"""MongoDB persistence for Website Builder project metadata."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from backend.database.connection import mongodb


def _projects():
    if mongodb.database is None:
        raise RuntimeError("MongoDB is not connected.")
    return mongodb.database["projects"]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


async def create_project(document: dict[str, Any]) -> dict[str, Any]:
    payload = dict(document)
    payload.setdefault("created_at", utc_now())
    payload.setdefault("updated_at", payload["created_at"])
    await _projects().insert_one(payload)
    payload.pop("_id", None)
    return payload


async def get_user_project(project_id: str, user_id: str) -> dict[str, Any] | None:
    project = await _projects().find_one(
        {"project_id": project_id, "user_id": user_id},
        {"_id": 0},
    )
    return project


async def list_user_projects(user_id: str, limit: int = 50) -> list[dict[str, Any]]:
    cursor = (
        _projects()
        .find({"user_id": user_id}, {"_id": 0})
        .sort("updated_at", -1)
        .limit(limit)
    )
    return await cursor.to_list(length=limit)


async def update_project_metadata(
    project_id: str,
    user_id: str,
    updates: dict[str, Any],
) -> bool:
    """Update metadata only for the authenticated owner of a project."""
    payload = dict(updates)
    payload.pop("project_id", None)
    payload.pop("user_id", None)
    payload["updated_at"] = utc_now()

    result = await _projects().update_one(
        {"project_id": project_id, "user_id": user_id},
        {"$set": payload},
    )
    return result.matched_count > 0


async def delete_user_project(project_id: str, user_id: str) -> bool:
    """Delete metadata only when the authenticated user owns the project."""
    result = await _projects().delete_one({"project_id": project_id, "user_id": user_id})
    return result.deleted_count > 0
