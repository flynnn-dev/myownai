"""AgentResultAggregator: combines primary, child delegations, and verification evidence."""
from __future__ import annotations

from typing import Any


class AgentResultAggregator:
    def aggregate(
        self,
        *,
        primary_agent: str,
        step_results: list[dict[str, Any]],
        delegation_results: list[dict[str, Any]],
        evaluation: dict[str, Any],
    ) -> str:
        lines: list[str] = [f"Primary agent: {primary_agent}."]
        for sr in step_results:
            mark = "OK" if sr.get("ok") else "FAILED"
            lines.append(f"- [{mark}] {sr.get('tool')}: {sr.get('summary') or sr.get('error') or ''}")
        for dr in delegation_results:
            lines.append(f"- [Delegated -> {dr.get('to_agent')}] {dr.get('status')}: {dr.get('summary') or ''}")
        if evaluation:
            lines.append(
                f"Evaluation: completed={evaluation.get('completed')}, "
                f"evidence={evaluation.get('has_evidence')}, confidence={evaluation.get('confidence')}."
            )
            if evaluation.get("uncertainty_note"):
                lines.append(f"Note: {evaluation['uncertainty_note']}")
        return "\n".join(lines)


agent_aggregator = AgentResultAggregator()
