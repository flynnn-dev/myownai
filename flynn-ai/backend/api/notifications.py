"""Stage 6 Proactive Notifications, Intelligence Capabilities & Resource Management API."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ai import gemini_sdk
from intelligence.personality import INTERACTION_MODES, PERSONALITY_MODES
from intelligence.resource_manager import detect_hardware_profile, resource_cleaner
from proactive.monitor import proactive_monitor
from proactive.notifier import notification_manager
from proactive.preferences import add_rule, get_preferences, update_preferences

router = APIRouter(prefix="/api", tags=["notifications_resources"])


class NotificationSettingsReq(BaseModel):
    enabled: bool | None = None
    quiet_hours_enabled: bool | None = None
    quiet_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    quiet_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    timezone: str | None = None
    min_priority: Literal["low", "normal", "high", "critical"] | None = None
    sources: dict[str, bool] | None = None
    watched_apps: list[str] | None = None
    watched_folders: list[str] | None = None
    long_process_threshold_s: int | None = Field(default=None, ge=30, le=7200)


class MarkReadReq(BaseModel):
    notification_id: int | None = Field(default=None, ge=1)
    all: bool = False


class AddRuleReq(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    source: str = Field(min_length=1, max_length=60)
    priority: Literal["low", "normal", "high", "critical"] = "normal"
    message_contains: str = Field(default="", max_length=120)
    enabled: bool = True


@router.get("/notifications")
async def list_notifications(unread_only: bool = Query(default=False), limit: int = Query(default=50, ge=1, le=200)):
    items = notification_manager.list_notifications(unread_only=unread_only, limit=limit)
    return {"notifications": items, "unread_count": notification_manager.unread_count()}


@router.post("/notifications/read")
async def mark_notifications_read(req: MarkReadReq):
    updated = notification_manager.mark_read(notification_id=req.notification_id, all_items=req.all)
    return {"updated": updated, "unread_count": notification_manager.unread_count()}


@router.delete("/notifications/{notif_id:int}")
async def delete_notification(notif_id: int):
    if not notification_manager.delete(notif_id):
        raise HTTPException(status_code=404, detail=f"Notification #{notif_id} not found.")
    return {"deleted": True, "id": notif_id}


@router.get("/notifications/settings")
async def get_notification_settings():
    return {"settings": get_preferences()}


@router.put("/notifications/settings")
async def put_notification_settings(req: NotificationSettingsReq):
    try:
        return {"settings": update_preferences(req.model_dump(exclude_none=True))}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/notifications/rules")
async def create_notification_rule(req: AddRuleReq):
    return {"rule": add_rule(req.model_dump())}


@router.post("/notifications/check")
async def trigger_proactive_check():
    emitted = proactive_monitor.check_once()
    return {"emitted": emitted, "count": len(emitted)}


@router.get("/system/resources")
async def get_system_resources():
    caps = await gemini_sdk.model_capabilities()
    return {
        "hardware": detect_hardware_profile(),
        "gemini": {
            "capabilities": caps,
            "usage": gemini_sdk.get_usage_stats(limit=30),
        },
        "last_cleanup": resource_cleaner.last_cleanup,
        "personality_modes": PERSONALITY_MODES,
        "interaction_modes": INTERACTION_MODES,
    }


@router.post("/system/cleanup")
async def run_system_cleanup():
    return resource_cleaner.cleanup_all()
