"""Task / action / execution history (SQLite)."""
from __future__ import annotations

import json
from typing import Any

from database import db, utcnow

TASK_STATUSES = ("pending_approval", "invalid", "approved", "running", "completed", "failed", "rejected", "stopped")
ACTIVE_STATUSES = ("approved", "running")


def _action_row(row: dict) -> dict:
    row = dict(row)
    try:
        row["params"] = json.loads(row["params"])
    except (TypeError, json.JSONDecodeError):
        row["params"] = {}
    row["valid"] = bool(row["valid"])
    return row


class TaskStore:
    def create(self, *, conversation_id: int | None, instruction: str, summary: str, actions: list[dict],
               provider: str | None) -> dict:
        now = utcnow()
        all_valid = all(a["valid"] for a in actions)
        status = "pending_approval" if all_valid else "invalid"
        destructive = any(a.get("risk") == "destructive" for a in actions)
        with db.transaction():
            cur = db.execute(
                "INSERT INTO tasks(conversation_id, instruction, summary, status, requires_confirmation, provider, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (conversation_id, instruction[:2000], summary[:2000], status, int(destructive), provider, now, now),
            )
            task_id = int(cur.lastrowid)
            for pos, a in enumerate(actions):
                db.execute(
                    "INSERT INTO actions(task_id, position, type, params, description, valid, validation_error, risk, "
                    "status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (task_id, pos, a["type"], json.dumps(a["params"]), a["description"], int(a["valid"]),
                     a.get("validation_error"), a.get("risk", "normal"), "pending" if a["valid"] else "invalid"),
                )
        return self.get(task_id)  # type: ignore[return-value]

    def get(self, task_id: int) -> dict | None:
        task = db.query_one("SELECT * FROM tasks WHERE id=?", (task_id,))
        if not task:
            return None
        task["requires_confirmation"] = bool(task["requires_confirmation"])
        task["actions"] = [_action_row(r) for r in
                           db.query("SELECT * FROM actions WHERE task_id=? ORDER BY position", (task_id,))]
        return task

    def list(self, limit: int = 30) -> list[dict]:
        ids = [r["id"] for r in db.query("SELECT id FROM tasks WHERE mode='action' ORDER BY id DESC LIMIT ?", (limit,))]
        return [t for t in (self.get(i) for i in ids) if t]

    def set_status(self, task_id: int, status: str, error: str | None = None) -> None:
        assert status in TASK_STATUSES
        db.execute("UPDATE tasks SET status=?, error=?, updated_at=? WHERE id=?", (status, error, utcnow(), task_id))

    def transition(self, task_id: int, from_statuses: tuple[str, ...], to_status: str) -> bool:
        """Atomic compare-and-set so a task can never be approved/executed twice."""
        placeholders = ",".join("?" * len(from_statuses))
        cur = db.execute(
            f"UPDATE tasks SET status=?, error=NULL, updated_at=? WHERE id=? AND status IN ({placeholders})",
            (to_status, utcnow(), task_id, *from_statuses),
        )
        return cur.rowcount == 1

    def update_action(self, action_id: int, **fields: Any) -> None:
        allowed = {"status", "result", "error", "started_at", "finished_at"}
        sets = {k: v for k, v in fields.items() if k in allowed}
        if not sets:
            return
        cols = ", ".join(f"{k}=?" for k in sets)
        db.execute(f"UPDATE actions SET {cols} WHERE id=?", (*sets.values(), action_id))

    def cancel_remaining(self, task_id: int, reason: str) -> None:
        db.execute("UPDATE actions SET status='cancelled', error=? WHERE task_id=? AND status='pending'",
                   (reason, task_id))

    def has_active(self) -> bool:
        return db.query_one("SELECT 1 FROM tasks WHERE status IN ('running')") is not None

    def delete_history(self) -> int:
        """Delete finished task history. Running/approved tasks are kept."""
        cur = db.execute("DELETE FROM tasks WHERE mode='action' AND status NOT IN ('running', 'approved')")
        return cur.rowcount


tasks = TaskStore()
