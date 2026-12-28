"""AgentRouter: routes natural-language goals to specialized agents and bounded tool steps."""
from __future__ import annotations

import logging
import re
from typing import Any

from agents.registry import agent_registry
from ai.planner import parse_model_output
from ai.provider import ChatMessage, ProviderManager
from intelligence.tool_router import RISK_LOW, hash_tool_params, tool_registry

log = logging.getLogger("flynn.agents.router")

_SYSTEM_PROMPT = """You are FLYNN's multi-agent router.
Select the best primary agent and safe validated tool steps for the user's goal.
Available agents: personal_assistant, computer_control, browser_research, software_engineer, file_management, vision, scheduler, verification.
Available tools: system_summary, desktop_screenshot, screen_capture, file_search, file_inventory, file_organize_preview, apps_running, apps_launch, browser_status, dev_list_projects, scheduler_list, workflow_list, memory_search, verify_state.
Return ONLY JSON:
{
  "agent_id": "<one agent id>",
  "delegate_to": "<optional secondary agent id or empty>",
  "reason": "<short routing rationale>",
  "steps": [{"tool": "<tool_name>", "params": {}, "description": "<short step>"}]
}"""


def _deterministic_route(goal: str) -> dict[str, Any]:
    low = (goal or "").lower()
    if any(k in low for k in ("screenshot", "on my screen", "what is on", "window", "vision")):
        return {
            "agent_id": "vision",
            "delegate_to": "verification",
            "reason": "Visual screen inspection requested.",
            "steps": [{"tool": "screen_capture", "params": {"mode": "desktop"}, "description": "Capture desktop screen"}],
        }
    if any(k in low for k in ("file", "folder", "downloads", "duplicate", "inventory", "organize")):
        return {
            "agent_id": "file_management",
            "delegate_to": "verification",
            "reason": "File/workspace task routed to File Management Agent.",
            "steps": [{"tool": "file_inventory", "params": {}, "description": "Inspect workspace inventory"}],
        }
    if any(k in low for k in ("code", "project", "repo", "bug", "test", "build", "debug")):
        return {
            "agent_id": "software_engineer",
            "delegate_to": "verification",
            "reason": "Engineering task routed to Software Engineer Agent.",
            "steps": [{"tool": "dev_list_projects", "params": {}, "description": "List registered projects"}],
        }
    if any(k in low for k in ("research", "browser", "website", "url", "tab", "compare")):
        return {
            "agent_id": "browser_research",
            "delegate_to": "verification",
            "reason": "Browser/research task routed to Browser Research Agent.",
            "steps": [{"tool": "browser_status", "params": {}, "description": "Check managed browser state"}],
        }
    if any(k in low for k in ("schedule", "remind", "workflow", "every morning", "cron")):
        return {
            "agent_id": "scheduler",
            "delegate_to": "",
            "reason": "Scheduling task routed to Scheduler Agent.",
            "steps": [
                {"tool": "scheduler_list", "params": {}, "description": "List active schedules"},
                {"tool": "workflow_list", "params": {}, "description": "List workflows"},
            ],
        }
    if any(k in low for k in ("open notepad", "launch", "ram", "cpu", "process", "running app", "gpu")):
        m = re.search(r"\b(?:open|launch)\s+(notepad|calculator|chrome|paint|explorer)\b", low)
        if m:
            return {
                "agent_id": "computer_control",
                "delegate_to": "verification",
                "reason": "Application launch routed to Computer Control Agent.",
                "steps": [{"tool": "apps_launch", "params": {"app": m.group(1)}, "description": f"Launch {m.group(1)}"}],
            }
        return {
            "agent_id": "computer_control",
            "delegate_to": "verification",
            "reason": "System/process inspection routed to Computer Control Agent.",
            "steps": [
                {"tool": "system_summary", "params": {}, "description": "Inspect CPU/RAM/GPU usage"},
                {"tool": "apps_running", "params": {"sort_by": "ram", "limit": 10}, "description": "List top RAM processes"},
            ],
        }
    if any(k in low for k in ("verify", "check state", "confirm")):
        return {
            "agent_id": "verification",
            "delegate_to": "",
            "reason": "Verification request routed directly to Verification Agent.",
            "steps": [{"tool": "verify_state", "params": {"kind": "system"}, "description": "Verify system state"}],
        }
    return {
        "agent_id": "personal_assistant",
        "delegate_to": "",
        "reason": "General productivity request.",
        "steps": [
            {"tool": "system_summary", "params": {}, "description": "Collect current system snapshot"},
            {"tool": "memory_search", "params": {"query": goal[:120], "limit": 5}, "description": "Retrieve relevant memories"},
        ],
    }


class AgentRouter:
    async def route(
        self,
        manager: ProviderManager | None,
        goal: str,
        *,
        explicit_agent_id: str | None = None,
        context_text: str = "",
    ) -> dict[str, Any]:
        plan = _deterministic_route(goal)
        if manager is not None and not explicit_agent_id:
            try:
                msgs: list[ChatMessage] = [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": f"Goal: {goal}\nContext:\n{context_text[:1000]}"},
                ]
                res = await manager.complete(msgs, json_mode=True)
                data, ok = parse_model_output(res.text)
                if ok and isinstance(data, dict) and data.get("agent_id"):
                    if agent_registry.get(str(data["agent_id"])):
                        raw_steps = data.get("steps") or []
                        valid_steps = [
                            s for s in raw_steps
                            if isinstance(s, dict) and tool_registry.get(str(s.get("tool") or "")) is not None
                        ]
                        if valid_steps:
                            plan = {
                                "agent_id": str(data["agent_id"]),
                                "delegate_to": str(data.get("delegate_to") or ""),
                                "reason": str(data.get("reason") or plan["reason"])[:300],
                                "steps": valid_steps[:6],
                            }
            except Exception as exc:
                log.debug("AgentRouter AI fallback to deterministic route: %s", exc)

        if explicit_agent_id and agent_registry.get(explicit_agent_id):
            plan["agent_id"] = explicit_agent_id
            plan["reason"] = f"Explicitly routed to '{explicit_agent_id}'."

        # Annotate risk levels & parameter hashes for approval binding.
        enriched_steps = []
        requires_approval = False
        for s in plan.get("steps", []):
            tname = str(s.get("tool") or "")
            params = dict(s.get("params") or {})
            spec = tool_registry.get(tname)
            risk = spec.risk_level if spec else RISK_LOW
            if risk != RISK_LOW:
                requires_approval = True
            enriched_steps.append({
                "tool": tname,
                "params": params,
                "params_hash": hash_tool_params(tname, params),
                "description": str(s.get("description") or tname)[:200],
                "risk_level": risk,
                "idempotent": bool(spec.idempotent) if spec else True,
            })
        plan["steps"] = enriched_steps
        plan["requires_approval"] = requires_approval
        return plan


agent_router = AgentRouter()
