"""Autonomous task lifecycle manager & WebSocket live update hub."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import WebSocket

from agent.executor import agent_executor
from agent.planner import plan_autonomous_task
from agent.task_state import RISK_HIGH, RISK_LABELS
from agent.task_validator import compute_params_hash
from ai.provider import ProviderManager
from database import db, utcnow
from memory import agent_memory
from memory.conversation import conversations
from memory.settings import settings_store
from vision import visual_memory

log = logging.getLogger("flynn.agent.manager")


class WebSocketHub:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def broadcast(self, event: str, payload: dict[str, Any]) -> None:
        if not self._clients:
            return
        msg = json.dumps({"event": event, "data": payload, "ts": utcnow()})
        dead: list[WebSocket] = []
        for ws in list(self._clients):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.discard(ws)

    def broadcast_sync(self, event: str, payload: dict[str, Any]) -> None:
        if self._loop and self._clients:
            asyncio.run_coroutine_threadsafe(self.broadcast(event, payload), self._loop)


ws_hub = WebSocketHub()


def _parse_step(row: dict) -> dict:
    out = dict(row)
    try:
        out["params"] = json.loads(out["params"])
    except (TypeError, json.JSONDecodeError):
        out["params"] = {}
    out["valid"] = bool(out["valid"])
    out["approved"] = bool(out["approved"])
    out["risk_label"] = RISK_LABELS.get(int(out.get("risk_level", 1)), "Low Risk")
    return out


class AgentTaskManager:
    def __init__(self) -> None:
        agent_executor.on_event = self._on_executor_event
        agent_executor.on_completed = self._on_executor_completed

    def _on_executor_event(self, event_type: str, payload: dict) -> None:
        task_id = payload.get("task_id")
        task = self.get_task(task_id) if task_id else None
        ws_hub.broadcast_sync(event_type, {"payload": payload, "task": task})

    def _on_executor_completed(self, task_id: int) -> None:
        task = self.get_task(task_id)
        if not task or not task.get("conversation_id"):
            return
        lines = [
            f"{s['step_index']}. {s['description']} — {s['status']}" + (f" ({s['result'] or s['error']})" if (s.get('result') or s.get('error')) else "")
            for s in task.get("steps", [])
        ]
        note = f"Autonomous Task #{task_id} {task['status']}." + (f" Error: {task['error']}" if task.get("error") else "")
        conversations.add_message(task["conversation_id"], "system", note + "\n" + "\n".join(lines), task_id=task_id)
        ws_hub.broadcast_sync("task_finished", {"task": task})

    async def create_plan(
        self,
        manager: ProviderManager,
        *,
        goal: str,
        conversation_id: int | None = None,
        include_vision: bool = True,
    ) -> dict:
        settings = settings_store.get_settings()
        preferences = settings_store.get_preferences()
        plan_res = await plan_autonomous_task(
            manager,
            goal=goal,
            preferences=preferences,
            settings=settings,
            include_vision=include_vision,
        )

        steps = plan_res.steps
        all_valid = all(s["valid"] for s in steps)
        max_risk = max((int(s["risk_level"]) for s in steps), default=1)
        has_high_risk = max_risk >= RISK_HIGH
        status = "WAITING_APPROVAL" if all_valid else "FAILED"
        now = utcnow()

        with db.transaction():
            cur = db.execute(
                "INSERT INTO tasks(conversation_id, instruction, summary, status, requires_confirmation, provider, "
                "mode, goal, current_step_index, total_steps, current_app, approval_level, paused, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 'autonomous', ?, 0, ?, ?, ?, 0, ?, ?)",
                (
                    conversation_id,
                    goal[:2000],
                    plan_res.summary,
                    status,
                    int(has_high_risk),
                    plan_res.provider,
                    goal[:2000],
                    len(steps),
                    (plan_res.screen_ctx.get("active_window") or {}).get("process") or "Desktop",
                    max_risk,
                    now,
                    now,
                ),
            )
            task_id = int(cur.lastrowid)
            for idx, s in enumerate(steps, start=1):
                db.execute(
                    "INSERT INTO task_steps(task_id, step_index, action_type, params, params_hash, description, "
                    "expected_result, validation_condition, risk_level, risk_reason, consequence, valid, "
                    "validation_error, approved, approved_hash, status, retry_count, max_retries) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, 0, ?)",
                    (
                        task_id,
                        idx,
                        s["action_type"],
                        json.dumps(s["params"]),
                        s["params_hash"],
                        s["description"],
                        s["expected_result"],
                        s["validation_condition"],
                        s["risk_level"],
                        s.get("risk_reason"),
                        s["consequence"],
                        int(s["valid"]),
                        s.get("validation_error"),
                        "WAITING_APPROVAL" if s["valid"] else "FAILED",
                        s["max_retries"],
                    ),
                )

        if plan_res.screen_ctx:
            visual_memory.save_observation(
                source="vision",
                context=plan_res.screen_ctx,
                summary=f"Initial desktop state before planning task #{task_id}: {goal[:160]}",
                task_id=task_id,
            )

        agent_memory.log_execution(
            task_id,
            "PLAN",
            f"Planned {len(steps)} step(s) via {plan_res.provider} ({plan_res.model}); max risk level {max_risk}.",
        )
        if not all_valid:
            bad = [s["validation_error"] for s in steps if not s["valid"]]
            db.execute("UPDATE tasks SET error=? WHERE id=?", ("; ".join(bad)[:500], task_id))
            agent_memory.log_execution(task_id, "PLAN", f"Validation errors: {'; '.join(bad)}", level="error")

        db.audit("agent_task_planned", task_id=task_id, steps=len(steps), max_risk=max_risk, status=status)
        task = self.get_task(task_id)
        ws_hub.broadcast_sync("task_planned", {"task": task})
        return {
            "task": task,
            "provider": {
                "name": plan_res.provider,
                "model": plan_res.model,
                "latency_ms": plan_res.latency_ms,
                "fallback_used": plan_res.fallback_used,
                "errors": plan_res.errors,
            },
        }

    def get_task(self, task_id: int) -> dict | None:
        row = db.query_one("SELECT * FROM tasks WHERE id=? AND mode='autonomous'", (task_id,))
        if not row:
            return None
        row["requires_confirmation"] = bool(row["requires_confirmation"])
        row["paused"] = bool(row.get("paused", 0))
        steps = [
            _parse_step(s)
            for s in db.query("SELECT * FROM task_steps WHERE task_id=? ORDER BY step_index", (task_id,))
        ]
        total = len(steps)
        done = sum(1 for s in steps if s["status"] == "COMPLETED")
        row["steps"] = steps
        row["progress_percent"] = int(round((done / total) * 100)) if total > 0 else 0
        row["logs"] = agent_memory.get_execution_logs(task_id, limit=150)
        obs = visual_memory.list_observations(task_id=task_id, limit=5)
        row["observations"] = obs
        return row

    def list_tasks(self, limit: int = 25) -> list[dict]:
        ids = [
            r["id"]
            for r in db.query("SELECT id FROM tasks WHERE mode='autonomous' ORDER BY id DESC LIMIT ?", (limit,))
        ]
        return [t for t in (self.get_task(i) for i in ids) if t]

    def approve_task(self, task_id: int, *, approve_high_risk: bool = False) -> dict:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Autonomous task #{task_id} not found.")
        if task["status"] != "WAITING_APPROVAL":
            raise ValueError(f"Task is '{task['status']}', not awaiting approval.")
        steps = task["steps"]
        if not all(s["valid"] for s in steps):
            raise ValueError("Task contains invalid steps and cannot be approved.")

        high_risk_steps = [s for s in steps if int(s["risk_level"]) >= RISK_HIGH]
        if high_risk_steps and not approve_high_risk:
            raise PermissionError(
                f"Task includes {len(high_risk_steps)} High-Risk (Level 3) step(s) requiring separate confirmation."
            )

        with db.transaction():
            for s in steps:
                p_hash = compute_params_hash(s["action_type"], s["params"])
                db.execute(
                    "UPDATE task_steps SET approved=1, approved_hash=?, status='PENDING' WHERE id=?",
                    (p_hash, s["id"]),
                )
            db.execute(
                "UPDATE tasks SET status='PENDING', updated_at=? WHERE id=?",
                (utcnow(), task_id),
            )
        agent_memory.log_execution(
            task_id,
            "APPROVAL",
            f"User approved {len(steps)} step(s) (high_risk_confirmed={approve_high_risk}).",
            level="approval",
        )
        db.audit("agent_task_approved", task_id=task_id, approve_high_risk=approve_high_risk)
        updated = self.get_task(task_id)
        ws_hub.broadcast_sync("task_updated", {"task": updated})
        return updated  # type: ignore[return-value]

    def start_task(self, task_id: int) -> dict:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Autonomous task #{task_id} not found.")
        if task["status"] != "PENDING":
            raise ValueError(f"Task is '{task['status']}'. Approve it before starting.")
        for s in task["steps"]:
            p_hash = compute_params_hash(s["action_type"], s["params"])
            if not s["approved"] or s["approved_hash"] != p_hash:
                raise PermissionError("Unapproved or parameter-modified step detected; re-approval required.")
        agent_executor.start(task_id, task["steps"], goal=task["goal"] or task["instruction"])
        return self.get_task(task_id)  # type: ignore[return-value]

    def reject_task(self, task_id: int, reason: str | None = None) -> dict:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Autonomous task #{task_id} not found.")
        if task["status"] not in ("WAITING_APPROVAL", "PENDING"):
            raise ValueError(f"Task is '{task['status']}' and cannot be rejected.")
        msg = f"Rejected by user{f': {reason}' if reason else ''}"
        with db.transaction():
            db.execute(
                "UPDATE task_steps SET status='CANCELLED', error=? WHERE task_id=? AND status IN ('WAITING_APPROVAL', 'PENDING')",
                (msg, task_id),
            )
            db.execute(
                "UPDATE tasks SET status='CANCELLED', error=?, updated_at=? WHERE id=?",
                (msg, utcnow(), task_id),
            )
        agent_memory.log_execution(task_id, "APPROVAL", msg, level="warn")
        db.audit("agent_task_rejected", task_id=task_id, reason=reason)
        updated = self.get_task(task_id)
        ws_hub.broadcast_sync("task_updated", {"task": updated})
        return updated  # type: ignore[return-value]

    def pause_task(self, task_id: int) -> dict:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Autonomous task #{task_id} not found.")
        if not agent_executor.pause(task_id):
            raise ValueError(f"Task #{task_id} is not currently executing.")
        return self.get_task(task_id)  # type: ignore[return-value]

    def resume_task(self, task_id: int) -> dict:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Autonomous task #{task_id} not found.")
        if not agent_executor.resume(task_id):
            raise ValueError(f"Task #{task_id} is not currently executing.")
        return self.get_task(task_id)  # type: ignore[return-value]

    def stop_task(self, task_id: int) -> dict:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(f"Autonomous task #{task_id} not found.")
        if task["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            return task
        if agent_executor.current_task_id == task_id:
            agent_executor.stop(task_id, source="api")
        else:
            with db.transaction():
                db.execute(
                    "UPDATE task_steps SET status='CANCELLED', error='Stopped by user' "
                    "WHERE task_id=? AND status NOT IN ('COMPLETED', 'FAILED')",
                    (task_id,),
                )
                db.execute(
                    "UPDATE tasks SET status='CANCELLED', paused=0, error='Stopped by user', updated_at=? WHERE id=?",
                    (utcnow(), task_id),
                )
            agent_memory.log_execution(task_id, "SYSTEM", "Stopped by user.", level="warn")
        updated = self.get_task(task_id)
        ws_hub.broadcast_sync("task_updated", {"task": updated})
        return updated  # type: ignore[return-value]

    def delete_history(self) -> int:
        cur = db.execute(
            "DELETE FROM tasks WHERE mode='autonomous' AND status IN ('COMPLETED', 'FAILED', 'CANCELLED')"
        )
        return cur.rowcount


task_manager = AgentTaskManager()
