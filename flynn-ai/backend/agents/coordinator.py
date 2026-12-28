"""AgentCoordinator: bounded multi-agent execution, delegation, approval gates & self-evaluation."""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from typing import Any

from agents.aggregator import agent_aggregator
from agents.execution_manager import agent_execution_manager
from agents.permission_manager import agent_permissions
from agents.registry import agent_registry
from agents.router import agent_router
from ai.provider import ProviderManager
from database import utcnow
from evaluation.classifier import failure_classifier
from evaluation.evaluator import task_evaluator
from evaluation.retry_policy import retry_policy
from intelligence.tool_router import RISK_LOW, tool_router


def _plan_hash(steps: list[dict[str, Any]]) -> str:
    canonical = json.dumps(
        [{"tool": s.get("tool"), "params": s.get("params") or {}} for s in steps],
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


class AgentCoordinator:
    async def execute_goal(
        self,
        manager: ProviderManager | None,
        *,
        goal: str,
        agent_id: str | None = None,
        conversation_id: int | None = None,
        context_bundle: dict[str, Any] | None = None,
        auto_approve_low: bool = True,
        background: bool = False,
        parent_exec_id: int | None = None,
        depth: int = 0,
        visited_agents: set[str] | None = None,
    ) -> dict[str, Any]:
        ctx_text = (context_bundle or {}).get("summary_text", "")
        plan = await agent_router.route(manager, goal, explicit_agent_id=agent_id, context_text=ctx_text)
        chosen_agent = plan["agent_id"]
        agent_permissions.check_agent_enabled(chosen_agent)
        steps = plan.get("steps", [])
        phash = _plan_hash(steps)
        needs_approval = bool(plan.get("requires_approval")) or (not auto_approve_low and bool(steps))

        ex = agent_execution_manager.create(
            agent_id=chosen_agent,
            goal=goal,
            conversation_id=conversation_id,
            parent_exec_id=parent_exec_id,
            depth=depth,
            plan=plan,
            status="AWAITING_APPROVAL" if needs_approval else "RUNNING",
            requires_approval=needs_approval,
            approved_hash=phash,
        )
        if needs_approval:
            ev = task_evaluator.evaluate(
                execution_id=ex["id"],
                task_ref=f"agent_exec:{ex['id']}",
                tool_results=[],
                error="approval_required: awaiting user confirmation bound to exact plan hash",
            )
            return agent_execution_manager.update(
                ex["id"],
                evaluation_id=ev.get("id"),
                result_summary=f"Agent '{chosen_agent}' prepared {len(steps)} step(s) requiring user approval.",
            )

        if background:
            asyncio.create_task(self._run_execution(ex["id"], manager, visited_agents=visited_agents))
            return ex
        return await self._run_execution(ex["id"], manager, visited_agents=visited_agents)

    async def approve_and_run(
        self,
        exec_id: int,
        manager: ProviderManager | None,
        *,
        approve_high_risk: bool = False,
    ) -> dict[str, Any]:
        ex = agent_execution_manager.get(exec_id)
        if not ex:
            raise KeyError(f"Agent execution #{exec_id} not found.")
        if ex["status"] != "AWAITING_APPROVAL":
            raise RuntimeError(f"Execution #{exec_id} is not awaiting approval (status={ex['status']}).")
        steps = ex.get("steps") or (ex.get("plan") or {}).get("steps") or []
        current_hash = _plan_hash(steps)
        if ex.get("approved_hash") and ex["approved_hash"] != current_hash:
            raise PermissionError("Plan parameters changed since approval request; fresh approval required.")
        has_high = any(s.get("risk_level") == "HIGH" for s in steps)
        if has_high and not approve_high_risk:
            raise PermissionError("Explicit high-risk confirmation is required for this execution.")
        agent_execution_manager.update(exec_id, approved=1, status="RUNNING", approved_hash=current_hash)
        return await self._run_execution(exec_id, manager, user_approved=True)

    async def _run_execution(
        self,
        exec_id: int,
        manager: ProviderManager | None,
        *,
        user_approved: bool = False,
        visited_agents: set[str] | None = None,
    ) -> dict[str, Any]:
        ex = agent_execution_manager.get(exec_id)
        if not ex:
            return {}
        agent_id = ex["agent_id"]
        agent = agent_registry.get(agent_id) or {"max_tool_calls": 12, "timeout_s": 120.0}
        plan = ex.get("plan") or {}
        steps = list(plan.get("steps") or ex.get("steps") or [])
        visited = set(visited_agents or set()) | {agent_id}
        started = time.monotonic()
        timeout_s = float(agent.get("timeout_s", 120.0))
        max_calls = int(agent.get("max_tool_calls", 12))

        step_results: list[dict[str, Any]] = []
        delegation_results: list[dict[str, Any]] = []
        calls_used = 0
        last_error: str | None = None
        all_idempotent = True

        for idx, s in enumerate(steps):
            if agent_execution_manager.is_cancelled(exec_id):
                last_error = "Cancelled by user"
                break
            if time.monotonic() - started > timeout_s:
                last_error = f"Execution timeout exceeded ({timeout_s:.0f}s)."
                break
            if calls_used >= max_calls:
                last_error = f"Tool call budget exhausted ({max_calls})."
                break

            tname = str(s.get("tool") or "")
            params = dict(s.get("params") or {})
            p_hash = str(s.get("params_hash") or "")
            idem = bool(s.get("idempotent", True))
            if not idem:
                all_idempotent = False

            try:
                agent_permissions.check_tool(agent_id, tname)
                attempt = 0
                while True:
                    try:
                        calls_used += 1
                        res = await tool_router.execute(
                            tname,
                            params,
                            agent_id=agent_id,
                            approved=user_approved or (s.get("risk_level") == RISK_LOW),
                            approved_hash=p_hash if user_approved else None,
                        )
                        step_results.append({**res, "step_index": idx})
                        retry_policy.record(f"{exec_id}:{idx}:{p_hash}", res)
                        break
                    except Exception as inner_exc:
                        fc = failure_classifier.classify(str(inner_exc))
                        if retry_policy.should_retry(fc, attempt, idempotent=idem):
                            attempt += 1
                            await asyncio.sleep(0.25 * attempt)
                            continue
                        raise
            except Exception as exc:
                last_error = str(exc)
                step_results.append({"step_index": idx, "tool": tname, "ok": False, "error": last_error, "evidence": {}})
                break

        # Bounded delegation to Verification Agent when configured & no fatal error/cancel.
        delegate_to = str(plan.get("delegate_to") or "").strip()
        if (
            delegate_to
            and not agent_execution_manager.is_cancelled(exec_id)
            and last_error is None
            and delegate_to != agent_id
            and delegate_to not in visited
        ):
            try:
                agent_permissions.check_delegation(
                    from_agent=agent_id,
                    to_agent=delegate_to,
                    current_depth=int(ex.get("depth", 0)),
                    visited_agents=visited,
                    tool_calls_used=calls_used,
                )
                agent_execution_manager.update(exec_id, status="VERIFYING", tool_calls_used=calls_used)
                child = agent_execution_manager.create(
                    agent_id=delegate_to,
                    goal=f"Verify execution #{exec_id}: {ex['goal'][:160]}",
                    conversation_id=ex.get("conversation_id"),
                    parent_exec_id=exec_id,
                    depth=int(ex.get("depth", 0)) + 1,
                    plan={"steps": [{"tool": "verify_state", "params": {"kind": "system"}, "description": "Verify system evidence", "risk_level": "LOW", "idempotent": True}]},
                    status="RUNNING",
                )
                v_res = await tool_router.execute("verify_state", {"kind": "system"}, agent_id=delegate_to)
                calls_used += 1
                agent_execution_manager.update(
                    child["id"],
                    status="COMPLETED" if v_res.get("ok") else "FAILED",
                    tool_calls_used=1,
                    result_summary=v_res.get("summary", ""),
                    evidence_json=json.dumps([v_res.get("evidence") or {}]),
                    finished_at=utcnow(),
                )
                agent_execution_manager.record_delegation(
                    parent_exec_id=exec_id,
                    child_exec_id=child["id"],
                    from_agent=agent_id,
                    to_agent=delegate_to,
                    reason="Verify observed tool evidence",
                    status="COMPLETED" if v_res.get("ok") else "FAILED",
                )
                delegation_results.append({"to_agent": delegate_to, "status": "COMPLETED" if v_res.get("ok") else "FAILED", "summary": v_res.get("summary", "")})
            except PermissionError as exc:
                agent_execution_manager.record_delegation(
                    parent_exec_id=exec_id,
                    child_exec_id=None,
                    from_agent=agent_id,
                    to_agent=delegate_to,
                    reason=str(exc),
                    status="BLOCKED",
                )

        ev = task_evaluator.evaluate(
            execution_id=exec_id,
            task_ref=f"agent_exec:{exec_id}",
            tool_results=step_results,
            error=last_error,
            all_idempotent=all_idempotent,
        )
        summary = agent_aggregator.aggregate(
            primary_agent=agent_id,
            step_results=step_results,
            delegation_results=delegation_results,
            evaluation=ev,
        )
        final_status = "CANCELLED" if agent_execution_manager.is_cancelled(exec_id) else (
            "COMPLETED" if ev["completed"] else "FAILED"
        )
        return agent_execution_manager.update(
            exec_id,
            status=final_status,
            tool_calls_used=calls_used,
            steps_json=json.dumps(step_results, default=str)[:24000],
            evidence_json=json.dumps(ev.get("evidence") or [], default=str)[:16000],
            result_summary=summary,
            evaluation_id=ev.get("id"),
            error=last_error,
            finished_at=utcnow(),
        )


agent_coordinator = AgentCoordinator()
