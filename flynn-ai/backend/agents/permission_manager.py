"""AgentPermissionManager: enforces scope, tool allowlist, delegation depth, cycles & budgets."""
from __future__ import annotations

from typing import Any

from agents.registry import agent_registry


class AgentPermissionManager:
    def check_agent_enabled(self, agent_id: str) -> dict[str, Any]:
        agent = agent_registry.get(agent_id)
        if not agent:
            raise KeyError(f"Unknown agent '{agent_id}'.")
        if not agent["enabled"]:
            raise PermissionError(f"Agent '{agent_id}' is currently disabled.")
        return agent

    def check_tool(self, agent_id: str, tool_name: str) -> None:
        agent = self.check_agent_enabled(agent_id)
        if tool_name not in agent["allowed_tools"]:
            raise PermissionError(f"Agent '{agent_id}' is not authorized to use tool '{tool_name}'.")

    def check_delegation(
        self,
        *,
        from_agent: str,
        to_agent: str,
        current_depth: int,
        visited_agents: set[str],
        tool_calls_used: int,
    ) -> dict[str, Any]:
        parent = self.check_agent_enabled(from_agent)
        child = self.check_agent_enabled(to_agent)
        if to_agent in visited_agents:
            raise PermissionError(f"Delegation cycle blocked: '{from_agent}' -> '{to_agent}'.")
        next_depth = current_depth + 1
        max_depth = min(int(parent["max_depth"]), int(child["max_depth"]))
        if next_depth > max_depth:
            raise PermissionError(f"Delegation depth limit ({max_depth}) exceeded for '{to_agent}'.")
        if tool_calls_used >= int(parent["max_tool_calls"]):
            raise PermissionError(f"Tool call budget ({parent['max_tool_calls']}) exhausted for '{from_agent}'.")
        return child


agent_permissions = AgentPermissionManager()
