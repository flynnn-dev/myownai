"""AgentRegistry: seeds and manages the 8 specialized FLYNN agents."""
from __future__ import annotations

import json
from typing import Any

from config import config
from database import db, utcnow

DEFAULT_AGENTS: list[dict[str, Any]] = [
    {
        "agent_id": "personal_assistant",
        "name": "Personal Assistant Agent",
        "role": "General Assistant",
        "description": "Handles everyday conversations, summaries, memory recall, and productivity coordination.",
        "scope": "general_conversation_and_memory",
        "allowed_tools": ["system_summary", "memory_search", "memory_save", "scheduler_list", "workflow_list", "apps_running", "file_search", "dev_list_projects"],
    },
    {
        "agent_id": "computer_control",
        "name": "Computer Control Agent",
        "role": "Desktop Operator",
        "description": "Inspects and operates approved Windows applications and desktop workflows safely.",
        "scope": "windows_desktop_control",
        "allowed_tools": ["system_summary", "desktop_screenshot", "screen_capture", "apps_running", "apps_launch", "verify_state"],
    },
    {
        "agent_id": "browser_research",
        "name": "Browser Research Agent",
        "role": "Web Researcher",
        "description": "Coordinates browser status, web research, source extraction, and comparisons.",
        "scope": "web_research_and_browser",
        "allowed_tools": ["browser_status", "memory_search"],
    },
    {
        "agent_id": "software_engineer",
        "name": "Software Engineer Agent",
        "role": "Coding Agent",
        "description": "Inspects registered projects, reviews code, plans engineering tasks, and coordinates verification.",
        "scope": "software_engineering",
        "allowed_tools": ["dev_list_projects", "memory_search"],
    },
    {
        "agent_id": "file_management",
        "name": "File Management Agent",
        "role": "Workspace Organizer",
        "description": "Searches, inventories, and previews organization of files inside approved workspaces.",
        "scope": "workspace_file_management",
        "allowed_tools": ["file_search", "file_inventory", "file_organize_preview", "verify_state"],
    },
    {
        "agent_id": "vision",
        "name": "Vision Agent",
        "role": "Screen & Multimodal Analyst",
        "description": "Captures requested screen views and analyzes images, screenshots, and documents.",
        "scope": "visual_and_multimodal_perception",
        "allowed_tools": ["desktop_screenshot", "screen_capture"],
    },
    {
        "agent_id": "scheduler",
        "name": "Scheduler Agent",
        "role": "Routine Coordinator",
        "description": "Manages reminders, recurring schedules, and reusable workflows.",
        "scope": "scheduling_and_workflows",
        "allowed_tools": ["scheduler_list", "workflow_list"],
    },
    {
        "agent_id": "verification",
        "name": "Verification Agent",
        "role": "Outcome Verifier",
        "description": "Independently verifies that actions and task outcomes produced observable evidence.",
        "scope": "evidence_verification",
        "allowed_tools": ["verify_state", "system_summary", "desktop_screenshot", "apps_running", "file_inventory", "browser_status"],
    },
]


def _hydrate(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["enabled"] = bool(out.get("enabled", 1))
    try:
        out["allowed_tools"] = json.loads(out.pop("allowed_tools_json", "[]") or "[]")
    except Exception:
        out["allowed_tools"] = []
    return out


class AgentRegistry:
    def ensure_seeded(self) -> None:
        now = utcnow()
        for a in DEFAULT_AGENTS:
            db.execute(
                "INSERT OR IGNORE INTO agents(agent_id, name, role, description, scope, allowed_tools_json, enabled, max_depth, max_tool_calls, timeout_s, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
                (
                    a["agent_id"],
                    a["name"],
                    a["role"],
                    a["description"],
                    a["scope"],
                    json.dumps(a["allowed_tools"]),
                    config.max_agent_depth,
                    config.max_agent_tool_calls,
                    config.max_agent_timeout,
                    now,
                ),
            )

    def list_agents(self) -> list[dict[str, Any]]:
        self.ensure_seeded()
        rows = db.query("SELECT * FROM agents ORDER BY agent_id")
        return [_hydrate(r) for r in rows if r]  # type: ignore[misc]

    def get(self, agent_id: str) -> dict[str, Any] | None:
        self.ensure_seeded()
        return _hydrate(db.query_one("SELECT * FROM agents WHERE agent_id=?", (agent_id,)))

    def update(
        self,
        agent_id: str,
        *,
        enabled: bool | None = None,
        max_depth: int | None = None,
        max_tool_calls: int | None = None,
        timeout_s: float | None = None,
    ) -> dict[str, Any]:
        existing = self.get(agent_id)
        if not existing:
            raise KeyError(f"Agent '{agent_id}' not found.")
        db.execute(
            "UPDATE agents SET enabled=?, max_depth=?, max_tool_calls=?, timeout_s=?, updated_at=? WHERE agent_id=?",
            (
                1 if (enabled if enabled is not None else existing["enabled"]) else 0,
                max(1, min(5, int(max_depth if max_depth is not None else existing["max_depth"]))),
                max(1, min(40, int(max_tool_calls if max_tool_calls is not None else existing["max_tool_calls"]))),
                max(10.0, min(300.0, float(timeout_s if timeout_s is not None else existing["timeout_s"]))),
                utcnow(),
                agent_id,
            ),
        )
        return self.get(agent_id) or {}


agent_registry = AgentRegistry()
