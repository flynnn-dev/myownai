"""Health, session, system status, screenshot and audit endpoints."""
from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from agent.executor import agent_executor
from agents.registry import agent_registry
from ai import gemini_sdk
from automation.monitor import task_monitor
from automation.scheduler import task_scheduler
from automation.workflow_manager import workflow_manager
from browser.browser_manager import browser_manager
from computer import screenshot, windows
from computer.applications import available_apps
from computer.executor import executor
from computer.system_monitor import monitor
from config import VERSION, config
from database import db
from intelligence.resource_manager import detect_hardware_profile
from proactive.notifier import notification_manager
from screen.capture_manager import screen_capture_manager
from security import SESSION_TOKEN
from services import provider_manager
from terminal.command_manager import command_manager
from voice.session_manager import voice_session_manager
from workspace.manager import workspace_manager

router = APIRouter(prefix="/api", tags=["system"])
STARTED_AT = time.time()
hotkey_state: dict = {"combo": None, "error": None}


@router.get("/health")
async def health():
    return {"status": "ok", "name": "FLYNN", "version": VERSION, "uptime_s": round(time.time() - STARTED_AT, 1)}


@router.get("/session")
async def session():
    return {"token": SESSION_TOKEN, "version": VERSION}


@router.get("/system")
async def system(force: bool = False):
    ai = await provider_manager.status(force=force)
    try:
        resolution = screenshot.get_resolution()
    except Exception:
        resolution = None
    try:
        active_window = windows.identify_window()
    except Exception:
        active_window = None
    return {
        "resources": monitor.snapshot(),
        "app": {
            "status": "online",
            "version": VERSION,
            "uptime_s": round(time.time() - STARTED_AT, 1),
            "executor": executor.status(),
            "agent_executor": agent_executor.status(),
            "browser": browser_manager.status(),
            "developer": {
                "projects_count": len(workspace_manager.list_projects()),
                "running_commands": command_manager.running_count(),
            },
            "automation": {
                "active_tasks": task_monitor.active_count(),
                "workflows_enabled": sum(1 for w in workflow_manager.list_workflows() if w["enabled"]),
                "schedules_active": sum(1 for s in task_scheduler.list_tasks() if s["status"] == "active"),
            },
            "voice": {"active": voice_session_manager.status()["active"]},
            "screen_sharing": screen_capture_manager.status()["sharing_active"],
            "agents": {"count": len(agent_registry.list_agents()), "enabled": sum(1 for a in agent_registry.list_agents() if a["enabled"])},
            "notifications_unread": notification_manager.unread_count(),
            "gemini_usage": gemini_sdk.get_usage_stats(limit=5),
            "hardware": detect_hardware_profile(),
            "active_window": active_window,
            "emergency_hotkey": hotkey_state["combo"],
            "emergency_hotkey_error": hotkey_state["error"],
            "host": config.host,
            "port": config.port,
        },
        "ai": ai,
        "screen": resolution,
        "apps": available_apps(),
    }


@router.get("/screenshot")
async def get_screenshot(max_width: int = Query(1600, ge=320, le=7680), quality: int = Query(75, ge=30, le=95)):
    try:
        shot = await run_in_threadpool(screenshot.capture, max_width, quality)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Screenshot failed: {exc}") from exc
    db.audit("screenshot_captured", width=shot["width"], height=shot["height"])
    return shot


@router.get("/screenshot/last-action")
async def last_action_screenshot():
    if not executor.last_screenshot:
        raise HTTPException(status_code=404, detail="No screenshot has been captured by an action yet.")
    return executor.last_screenshot


@router.get("/audit")
async def audit(limit: int = Query(100, ge=1, le=1000)):
    rows = db.query("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))
    return {"entries": rows}
