"""Stage 6 Context Engine & Long-Term Memory API endpoints.

Note: static /api/memory/* routes are declared BEFORE /api/memory/{memory_id:int}.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from context.permission_manager import context_permissions
from context.summarizer import build_context_bundle, clear_snapshots
from memory.long_term import MEMORY_CATEGORIES, long_term_memory
from memory.settings import SettingsUpdate, settings_store

router = APIRouter(prefix="/api", tags=["context_memory"])


class ContextSettingsUpdateReq(BaseModel):
    context_enabled: bool | None = None
    context_ttl_minutes: int | None = Field(default=None, ge=5, le=1440)
    context_share_active_app: bool | None = None
    context_share_browser: bool | None = None
    context_share_project: bool | None = None


class MemoryPrivacyUpdateReq(BaseModel):
    memory_auto_extract: bool | None = None
    memory_semantic_enabled: bool | None = None
    cloud_upload_disclosure_required: bool | None = None


class MemoryCreateReq(BaseModel):
    category: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=8000)
    tags: list[str] = Field(default_factory=list)
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    source: str = Field(default="user", max_length=40)
    ttl_days: int | None = Field(default=None, ge=1, le=3650)


class MemoryUpdateReq(BaseModel):
    category: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, max_length=200)
    content: str | None = Field(default=None, max_length=8000)
    tags: list[str] | None = None
    importance: float | None = Field(default=None, ge=0.0, le=1.0)
    approved: bool | None = None
    ttl_days: int | None = Field(default=None, ge=1, le=3650)


# ============================================================ Context
@router.get("/context/current")
async def get_current_context(
    conversation_id: int | None = Query(default=None, ge=1),
    query: str = Query(default="", max_length=1000),
    project_id: int | None = Query(default=None, ge=1),
    persist: bool = Query(default=False),
):
    return await build_context_bundle(
        conversation_id=conversation_id, query=query, project_id=project_id, persist=persist
    )


@router.get("/context/settings")
async def get_context_settings():
    return {"settings": context_permissions.policy()}


@router.put("/context/settings")
async def put_context_settings(req: ContextSettingsUpdateReq):
    settings_store.update_settings(SettingsUpdate(**req.model_dump(exclude_none=True)))
    return {"settings": context_permissions.policy()}


@router.delete("/context/snapshots")
async def delete_context_snapshots(conversation_id: int | None = Query(default=None, ge=1)):
    return {"deleted": clear_snapshots(conversation_id=conversation_id)}


# ============================================================ Long-Term Memory (static routes first!)
@router.get("/memory/search")
async def search_memory(
    q: str = Query(default="", max_length=500),
    category: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=50),
    semantic: bool = Query(default=True),
    include_unapproved: bool = Query(default=False),
):
    items = await long_term_memory.search(
        q, category=category, limit=limit, semantic=semantic, include_unapproved=include_unapproved
    )
    return {"items": items, "count": len(items)}


@router.get("/memory/export")
async def export_memory(format: Literal["json", "markdown"] = Query(default="json")):
    return long_term_memory.export(fmt=format)


@router.get("/memory/privacy")
async def get_memory_privacy():
    s = settings_store.get_settings()
    return {
        "memory_auto_extract": bool(s.get("memory_auto_extract", True)),
        "memory_semantic_enabled": bool(s.get("memory_semantic_enabled", True)),
        "cloud_upload_disclosure_required": bool(s.get("cloud_upload_disclosure_required", True)),
        "categories": list(MEMORY_CATEGORIES),
    }


@router.put("/memory/privacy")
async def put_memory_privacy(req: MemoryPrivacyUpdateReq):
    settings_store.update_settings(SettingsUpdate(**req.model_dump(exclude_none=True)))
    return await get_memory_privacy()


@router.get("/memory")
async def list_memory(
    category: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    include_unapproved: bool = Query(default=True),
):
    items = long_term_memory.list_entries(category=category, limit=limit, include_unapproved=include_unapproved)
    return {"items": items, "categories": list(MEMORY_CATEGORIES)}


@router.post("/memory")
async def create_memory(req: MemoryCreateReq):
    try:
        item = await long_term_memory.create(
            category=req.category,
            title=req.title,
            content=req.content,
            tags=req.tags,
            importance=req.importance,
            source=req.source,
            ttl_days=req.ttl_days,
        )
        return {"item": item}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/memory/{memory_id:int}")
async def update_memory(memory_id: int, req: MemoryUpdateReq):
    try:
        item = await long_term_memory.update(memory_id, **req.model_dump(exclude_none=True))
        return {"item": item}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/memory/{memory_id:int}")
async def delete_memory(memory_id: int):
    try:
        long_term_memory.delete(memory_id)
        return {"deleted": True, "id": memory_id}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
