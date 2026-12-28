"""Conversation history and settings endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from agent.task_validator import AGENT_ACTION_TYPES
from ai.provider import ProviderError
from computer.actions import ACTION_TYPES
from computer.applications import available_apps
from config import config
from database import db
from memory.conversation import conversations
from memory.settings import PreferencesUpdate, SettingsUpdate, settings_store
from research import search_engine
from services import provider_manager
from workspace.manager import workspace_manager

router = APIRouter(prefix="/api", tags=["memory"])


# ------------------------------------------------------------------ history
@router.get("/history")
async def get_history(conversation_id: int | None = Query(default=None, ge=1), limit: int = Query(500, ge=1, le=5000)):
    conv_list = conversations.list_conversations()
    cid = conversation_id or conversations.latest_id()
    if conversation_id and not conversations.exists(conversation_id):
        raise HTTPException(status_code=404, detail=f"Conversation #{conversation_id} not found.")
    messages = conversations.get_messages(cid, limit) if cid else []
    return {"conversations": conv_list, "conversation_id": cid, "messages": messages}


@router.delete("/history")
async def delete_history(conversation_id: int | None = Query(default=None, ge=1)):
    if conversation_id:
        if not conversations.delete(conversation_id):
            raise HTTPException(status_code=404, detail=f"Conversation #{conversation_id} not found.")
        db.audit("conversation_deleted", conversation_id=conversation_id)
        return {"deleted": 1}
    count = conversations.clear_all()
    db.audit("history_cleared", count=count)
    return {"deleted": count}


@router.post("/history/new")
async def new_conversation():
    cid = conversations.create()
    return {"conversation_id": cid}


# ----------------------------------------------------------------- settings
class SettingsPayload(BaseModel):
    settings: SettingsUpdate | None = None
    preferences: PreferencesUpdate | None = None


def _settings_response() -> dict:
    return {
        "settings": settings_store.get_settings(),
        "preferences": settings_store.get_preferences(),
        "environment": {
            "openai_configured": config.openai_configured,
            "openai_base_url": config.cloud_base_url,
            "ollama_host": config.ollama_host,
            "default_openai_model": config.cloud_default_model,
            "default_ollama_model": config.ollama_model,
            "server_transcription": bool(config.openai_api_key or config.gemini_api_key),
            "gemini_model": config.gemini_model,
            "gemini_embed_model": config.gemini_embed_model,
            "multimodal_max_mb": config.multimodal_max_mb,
            "max_type_chars": config.max_type_chars,
            "agent_max_steps": config.agent_max_steps,
            "agent_max_retries": config.agent_max_retries,
            "search_providers": search_engine.available_providers(),
            "download_dir": str(config.download_dir),
            "report_dir": str(config.report_dir),
            "browser_profile_dir": str(config.browser_profile_dir),
            "projects_root": str(config.projects_root),
            "dev_command_timeout": config.dev_command_timeout,
            "dev_max_debug_retries": config.dev_max_debug_retries,
        },
        "action_types": ACTION_TYPES,
        "agent_action_types": AGENT_ACTION_TYPES,
        "apps": available_apps(),
    }


@router.get("/settings")
async def get_settings():
    return _settings_response()


@router.put("/settings")
async def put_settings(payload: SettingsPayload):
    before = settings_store.get_settings()
    if payload.settings:
        settings_store.update_settings(payload.settings)
    if payload.preferences:
        settings_store.update_preferences(payload.preferences)
    after = settings_store.get_settings()
    changed = {k: after[k] for k in after if after[k] != before.get(k)}
    db.audit("settings_updated", changed=changed, preferences_changed=bool(payload.preferences))
    return _settings_response()


@router.post("/settings/reset")
async def reset_settings():
    settings_store.reset_settings()
    db.audit("settings_reset")
    return _settings_response()


# ---------------------------------------------------------------- providers
@router.get("/providers/status")
async def providers_status(force: bool = False):
    return await provider_manager.status(force=force)


@router.get("/providers/{name}/models")
async def provider_models(name: str):
    if name not in ("cloud", "local"):
        raise HTTPException(status_code=404, detail="Provider must be 'cloud' or 'local'.")
    try:
        return {"provider": name, "models": await provider_manager.list_models(name)}
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
