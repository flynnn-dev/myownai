"""AgentExecutionManager: persistence, cancellation, and live WS broadcasts for agent runs."""
from __future__ import annotations

import json
import threading
import uuid
from typing import Any

from agent.task_manager import ws_hub
from database import db, utcnow


def _hydrate_exec(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["requires_approval"] = bool(out.get("requires_approval"))
    out["approved"] = bool(out.get("approved"))
    for src, dst in (("plan_json", "plan"), ("steps_json", "steps"), ("evidence_json", "evidence")):
        raw = out.pop(src, None)
        try:
            out[dst] = json.loads(raw) if raw else ({} if dst == "plan" else [])
        except Exception:
            out[dst] = {} if dst == "plan" else []
    if out.get("evaluation_id"):
        er = db.query_one("SELECT * FROM task_evaluations WHERE id=?", (out["evaluation_id"],))
        if er:
            ev = dict(er)
            for k in ("completed", "tool_succeeded", "has_evidence", "retry_safe", "needs_user_input"):
                ev[k] = bool(ev.get(k))
            for src, dst in (("evidence_json", "evidence"), ("recovery_plan_json", "recovery_plan")):
                try:
                    ev[dst] = json.loads(ev.pop(src, None) or ("{}" if dst == "recovery_plan" else "[]"))
                except Exception:
                    ev[dst] = {} if dst == "recovery_plan" else []
            out["evaluation"] = ev
    return out


class AgentExecutionManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel_flags: dict[int, threading.Event] = {}

    def create(
        self,
        *,
        agent_id: str,
        goal: str,
        conversation_id: int | None = None,
        parent_exec_id: int | None = None,
        depth: int = 0,
        plan: dict[str, Any] | None = None,
        status: str = "PENDING",
        requires_approval: bool = False,
        approved_hash: str | None = None,
    ) -> dict[str, Any]:
        uid = f"ax_{uuid.uuid4().hex[:12]}"
        now = utcnow()
        cur = db.execute(
            "INSERT INTO agent_executions(exec_uid, parent_exec_id, agent_id, conversation_id, goal, status, depth, tool_calls_used, plan_json, steps_json, result_summary, evidence_json, requires_approval, approved, approved_hash, started_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, '', '[]', ?, 0, ?, ?)",
            (
                uid,
                parent_exec_id,
                agent_id,
                conversation_id,
                goal[:2000],
                status,
                depth,
                json.dumps(plan or {}),
                json.dumps((plan or {}).get("steps", [])),
                1 if requires_approval else 0,
                approved_hash,
                now,
            ),
        )
        eid = int(cur.lastrowid)
        with self._lock:
            self._cancel_flags[eid] = threading.Event()
        ex = self.get(eid) or {}
        ws_hub.broadcast_sync("agent_execution_updated", {"agent_execution": ex})
        return ex

    def get(self, exec_id: int) -> dict[str, Any] | None:
        return _hydrate_exec(db.query_one("SELECT * FROM agent_executions WHERE id=?", (exec_id,)))

    def list_executions(self, limit: int = 30) -> list[dict[str, Any]]:
        rows = db.query("SELECT * FROM agent_executions ORDER BY id DESC LIMIT ?", (max(1, min(limit, 100)),))
        return [_hydrate_exec(r) for r in rows if r]  # type: ignore[misc]

    def list_delegations(self, limit: int = 50) -> list[dict[str, Any]]:
        return db.query("SELECT * FROM agent_delegations ORDER BY id DESC LIMIT ?", (max(1, min(limit, 200)),))

    def is_cancelled(self, exec_id: int) -> bool:
        with self._lock:
            ev = self._cancel_flags.get(exec_id)
            return bool(ev and ev.is_set())

    def cancel(self, exec_id: int, reason: str = "user") -> dict[str, Any]:
        with self._lock:
            ev = self._cancel_flags.get(exec_id)
            if ev:
                ev.set()
        ex = self.get(exec_id)
        if not ex:
            raise KeyError(f"Agent execution #{exec_id} not found.")
        if ex["status"] not in ("COMPLETED", "FAILED", "CANCELLED"):
            db.execute(
                "UPDATE agent_executions SET status='CANCELLED', error=?, finished_at=? WHERE id=?",
                (f"Cancelled by {reason}", utcnow(), exec_id),
            )
        updated = self.get(exec_id) or {}
        ws_hub.broadcast_sync("agent_execution_updated", {"agent_execution": updated})
        return updated

    def cancel_all(self, reason: str = "emergency_stop") -> int:
        with self._lock:
            ids = list(self._cancel_flags.keys())
            for ev in self._cancel_flags.values():
                ev.set()
        cur = db.execute(
            "UPDATE agent_executions SET status='CANCELLED', error=?, finished_at=? "
            "WHERE status IN ('PENDING', 'PLANNING', 'RUNNING', 'VERIFYING', 'AWAITING_APPROVAL')",
            (f"Cancelled by {reason}", utcnow()),
        )
        return int(cur.rowcount or len(ids))

    def record_delegation(
        self,
        *,
        parent_exec_id: int,
        child_exec_id: int | None,
        from_agent: str,
        to_agent: str,
        reason: str,
        status: str,
    ) -> int:
        now = utcnow()
        cur = db.execute(
            "INSERT INTO agent_delegations(parent_exec_id, child_exec_id, from_agent, to_agent, reason, status, created_at, finished_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (parent_exec_id, child_exec_id, from_agent, to_agent, reason[:300], status, now, now if status in ("COMPLETED", "FAILED") else None),
        )
        return int(cur.lastrowid)

    def update(self, exec_id: int, **fields: Any) -> dict[str, Any]:
        allowed = {
            "status", "tool_calls_used", "steps_json", "result_summary", "evidence_json",
            "evaluation_id", "approved", "approved_hash", "error", "finished_at",
        }
        sets = []
        vals = []
        for k, v in fields.items():
            if k not in allowed:
                continue
            sets.append(f"{k}=?")
            vals.append(v)
        if sets:
            vals.append(exec_id)
            db.execute(f"UPDATE agent_executions SET {', '.join(sets)} WHERE id=?", tuple(vals))
        ex = self.get(exec_id) or {}
        ws_hub.broadcast_sync("agent_execution_updated", {"agent_execution": ex})
        return ex


agent_execution_manager = AgentExecutionManager()
