"""Validated backend ToolRegistry & ToolRouter (no arbitrary shell execution)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from files import file_manager
from apps import app_manager
from computer import screenshot
from automation import workflow_manager, scheduler as sched_mod
from database import db

RISK_LOW = "LOW"
RISK_MODERATE = "MODERATE"
RISK_HIGH = "HIGH"


def hash_tool_params(tool_name: str, params: dict[str, Any]) -> str:
    canonical = json.dumps({"tool": tool_name, "params": params or {}}, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


@dataclass
class ToolSpec:
    name: str
    description: str
    agent_scopes: tuple[str, ...]
    risk_level: str
    idempotent: bool
    handler: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


async def _t_desktop_screenshot(params: dict[str, Any]) -> dict[str, Any]:
    max_w = int(params.get("max_width", 1280))
    shot = screenshot.capture(max_w, 72)
    return {"ok": True, "evidence": {"width": shot["width"], "height": shot["height"], "timestamp": shot["timestamp"]}, "summary": f"Captured desktop screenshot ({shot['width']}x{shot['height']})."}


async def _t_file_search(params: dict[str, Any]) -> dict[str, Any]:
    res = file_manager.search_files(
        str(params.get("directory") or ""),
        query=str(params.get("query") or ""),
        extension=str(params.get("extension") or ""),
        min_bytes=int(params.get("min_bytes", 0) or 0),
        limit=int(params.get("limit", 50)),
    )
    return {"ok": True, "evidence": {"count": len(res), "directory": params.get("directory")}, "results": res[:30], "summary": f"Found {len(res)} matching file(s)."}


async def _t_file_inventory(params: dict[str, Any]) -> dict[str, Any]:
    inv = file_manager.folder_inventory(str(params.get("directory") or ""))
    return {"ok": True, "evidence": {"total_files": inv.get("total_files", 0), "total_bytes": inv.get("total_bytes", 0)}, "inventory": inv, "summary": f"Inventoried {inv.get('total_files', 0)} file(s)."}


async def _t_file_organize_preview(params: dict[str, Any]) -> dict[str, Any]:
    prev = file_manager.preview_organize(str(params.get("directory") or ""), categories=params.get("categories"))
    moves = prev.get("moves", [])
    return {"ok": True, "evidence": {"planned_moves": len(moves)}, "preview": prev, "summary": f"Previewed {len(moves)} file move(s)."}


async def _t_apps_running(params: dict[str, Any]) -> dict[str, Any]:
    procs = app_manager.list_running(sort_by=str(params.get("sort_by", "ram")), limit=int(params.get("limit", 10)))
    return {"ok": True, "evidence": {"process_count": len(procs)}, "processes": procs, "summary": f"Retrieved {len(procs)} running process(es)."}


async def _t_apps_launch(params: dict[str, Any]) -> dict[str, Any]:
    res = app_manager.launch_app(str(params.get("app") or ""), target_path=params.get("target_path"))
    return {"ok": True, "evidence": {"launched": res.get("app"), "pid": res.get("pid")}, "result": res, "summary": f"Launched {res.get('app')}."}


async def _t_scheduler_list(_params: dict[str, Any]) -> dict[str, Any]:
    items = sched_mod.task_scheduler.list_tasks()
    return {"ok": True, "evidence": {"scheduled_count": len(items)}, "tasks": items[:25], "summary": f"Listed {len(items)} scheduled task(s)."}


async def _t_workflow_list(_params: dict[str, Any]) -> dict[str, Any]:
    items = workflow_manager.workflow_manager.list_workflows()
    return {"ok": True, "evidence": {"workflow_count": len(items)}, "workflows": items[:25], "summary": f"Listed {len(items)} workflow(s)."}


async def _t_memory_search(params: dict[str, Any]) -> dict[str, Any]:
    from memory.long_term import long_term_memory

    q = str(params.get("query") or "")
    items = await long_term_memory.search(q, category=params.get("category"), limit=int(params.get("limit", 8)))
    return {"ok": True, "evidence": {"match_count": len(items)}, "memories": items, "summary": f"Retrieved {len(items)} memory entry(ies)."}


async def _t_memory_save(params: dict[str, Any]) -> dict[str, Any]:
    from memory.long_term import long_term_memory

    entry = await long_term_memory.create(
        category=str(params.get("category") or "important_reference"),
        title=str(params.get("title") or "Saved note"),
        content=str(params.get("content") or ""),
        source="agent",
        approved=False,
        requires_approval=True,
    )
    return {"ok": True, "evidence": {"memory_id": entry.get("id"), "approved": entry.get("approved")}, "entry": entry, "summary": "Queued memory entry for user approval."}


async def _t_verify_state(params: dict[str, Any]) -> dict[str, Any]:
    kind = str(params.get("kind") or "system")
    if kind == "app":
        name = str(params.get("app") or "").lower()
        procs = app_manager.list_running(limit=80)
        found = any(name in str(p.get("name", "")).lower() for p in procs)
        return {"ok": found, "evidence": {"app": name, "running": found}, "summary": f"App '{name}' running={found}."}
    if kind == "file":
        from pathlib import Path

        path_str = str(params.get("path") or "")
        from files import workspace_guard

        resolved = workspace_guard.validate_path(path_str)
        exists = resolved.exists()
        size = resolved.stat().st_size if exists and resolved.is_file() else 0
        return {"ok": exists, "evidence": {"path": str(resolved), "exists": exists, "size_bytes": size}, "summary": f"File exists={exists} ({size} bytes)."}
    row = db.query_one("SELECT COUNT(*) AS c FROM tasks") or {"c": 0}
    return {"ok": True, "evidence": {"tasks_in_db": row["c"]}, "summary": f"System verified ({row['c']} historical tasks in SQLite)."}


async def _t_system_summary(_params: dict[str, Any]) -> dict[str, Any]:
    from computer.system_monitor import monitor

    snap = monitor.snapshot()
    cpu = snap.get("cpu", {}).get("percent", 0)
    ram = snap.get("ram", {}).get("percent", 0)
    gpu = snap.get("gpu")
    g_text = f", GPU {gpu['utilization_percent']}%" if gpu else ""
    return {"ok": True, "evidence": {"cpu_percent": cpu, "ram_percent": ram, "gpu": gpu}, "summary": f"CPU {cpu}%, RAM {ram}%{g_text}."}


async def _t_screen_capture(params: dict[str, Any]) -> dict[str, Any]:
    from screen.capture_manager import screen_capture_manager

    cap = screen_capture_manager.capture(mode=str(params.get("mode") or "desktop"), window_query=params.get("window_query"))
    return {"ok": True, "evidence": {"capture_id": cap["capture_id"], "width": cap["width"], "height": cap["height"]}, "summary": f"Captured {cap['mode']} ({cap['width']}x{cap['height']})."}


async def _t_dev_list_projects(_params: dict[str, Any]) -> dict[str, Any]:
    from workspace.manager import workspace_manager

    projects = workspace_manager.list_projects()
    return {"ok": True, "evidence": {"project_count": len(projects)}, "projects": projects[:15], "summary": f"Found {len(projects)} registered project(s)."}


async def _t_browser_status(_params: dict[str, Any]) -> dict[str, Any]:
    from browser.browser_manager import browser_manager

    st = browser_manager.status()
    return {"ok": True, "evidence": {"open": st.get("open"), "url": st.get("url")}, "status": st, "summary": f"Browser open={st.get('open')}."}


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._register_defaults()

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def list_tools(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for t in self._tools.values():
            if agent_id and agent_id not in t.agent_scopes:
                continue
            out.append({
                "name": t.name,
                "description": t.description,
                "agent_scopes": list(t.agent_scopes),
                "risk_level": t.risk_level,
                "idempotent": t.idempotent,
            })
        return out

    def _register_defaults(self) -> None:
        specs = [
            ToolSpec("system_summary", "Inspect live CPU, RAM, and GPU telemetry", ("personal_assistant", "computer_control", "verification"), RISK_LOW, True, _t_system_summary),
            ToolSpec("desktop_screenshot", "Capture primary desktop screenshot", ("vision", "computer_control", "verification"), RISK_LOW, True, _t_desktop_screenshot),
            ToolSpec("screen_capture", "Capture desktop or window via Screen Intelligence", ("vision", "computer_control"), RISK_LOW, True, _t_screen_capture),
            ToolSpec("file_search", "Search files inside approved automation workspaces", ("file_management", "personal_assistant"), RISK_LOW, True, _t_file_search),
            ToolSpec("file_inventory", "Inventory files and sizes inside approved workspaces", ("file_management", "verification"), RISK_LOW, True, _t_file_inventory),
            ToolSpec("file_organize_preview", "Preview file organization moves safely", ("file_management",), RISK_LOW, True, _t_file_organize_preview),
            ToolSpec("apps_running", "List running processes sorted by RAM/CPU", ("computer_control", "personal_assistant", "verification"), RISK_LOW, True, _t_apps_running),
            ToolSpec("apps_launch", "Launch an allowlisted Windows application", ("computer_control",), RISK_MODERATE, False, _t_apps_launch),
            ToolSpec("browser_status", "Read current Playwright browser status and URL", ("browser_research", "verification"), RISK_LOW, True, _t_browser_status),
            ToolSpec("dev_list_projects", "List registered developer workspace projects", ("software_engineer", "personal_assistant"), RISK_LOW, True, _t_dev_list_projects),
            ToolSpec("scheduler_list", "List configured scheduled tasks", ("scheduler", "personal_assistant"), RISK_LOW, True, _t_scheduler_list),
            ToolSpec("workflow_list", "List reusable automation workflows", ("scheduler", "personal_assistant"), RISK_LOW, True, _t_workflow_list),
            ToolSpec("memory_search", "Retrieve relevant long-term memory entries", ("personal_assistant", "software_engineer", "browser_research"), RISK_LOW, True, _t_memory_search),
            ToolSpec("memory_save", "Propose a new long-term memory entry (approval required)", ("personal_assistant",), RISK_MODERATE, False, _t_memory_save),
            ToolSpec("verify_state", "Verify observable state of an app, file, or database", ("verification", "computer_control", "file_management"), RISK_LOW, True, _t_verify_state),
        ]
        for s in specs:
            self.register(s)


class ToolRouter:
    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    async def execute(
        self,
        tool_name: str,
        params: dict[str, Any],
        *,
        agent_id: str,
        approved: bool = False,
        approved_hash: str | None = None,
    ) -> dict[str, Any]:
        spec = self.registry.get(tool_name)
        if spec is None:
            raise ValueError(f"Tool '{tool_name}' is not in the validated backend tool registry.")
        if agent_id not in spec.agent_scopes:
            raise PermissionError(f"Agent '{agent_id}' is not permitted to invoke tool '{tool_name}'.")
        p_hash = hash_tool_params(tool_name, params)
        if spec.risk_level in (RISK_MODERATE, RISK_HIGH):
            if not approved or (approved_hash and approved_hash != p_hash):
                raise PermissionError(f"Tool '{tool_name}' ({spec.risk_level}) requires approval bound to hash {p_hash}.")
        result = await spec.handler(params or {})
        return {**result, "tool": tool_name, "params_hash": p_hash, "risk_level": spec.risk_level, "idempotent": spec.idempotent}


tool_registry = ToolRegistry()
tool_router = ToolRouter(tool_registry)
