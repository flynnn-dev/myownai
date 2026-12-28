"""Intelligent task & observation memory helpers (Stage 2).

Stores and retrieves task summaries, execution outcomes, and visual observations
from SQLite. Retrieved text is always tagged as historical/untrusted context so
untrusted webpage content or past outputs are never promoted to system prompts.
"""
from __future__ import annotations

from database import db, utcnow


def recent_task_context(limit: int = 5) -> list[dict]:
    """Return compact summaries of recently completed/failed tasks for planner context."""
    rows = db.query(
        "SELECT id, mode, instruction, goal, status, result_summary, error, updated_at "
        "FROM tasks WHERE status IN ('COMPLETED', 'FAILED', 'completed', 'failed') "
        "ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    out = []
    for r in rows:
        label = r["goal"] or r["instruction"]
        outcome = r["result_summary"] or r["error"] or r["status"]
        out.append({
            "task_id": r["id"],
            "goal": label[:180],
            "status": r["status"],
            "outcome": str(outcome)[:240],
            "at": r["updated_at"],
        })
    return out


def log_execution(task_id: int, phase: str, message: str, *, step_id: int | None = None,
                  level: str = "info", details: str | None = None) -> dict:
    now = utcnow()
    cur = db.execute(
        "INSERT INTO execution_logs(task_id, step_id, level, phase, message, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (task_id, step_id, level, phase, message[:1000], details[:2000] if details else None, now),
    )
    return db.query_one("SELECT * FROM execution_logs WHERE id=?", (cur.lastrowid,)) or {}


def get_execution_logs(task_id: int, limit: int = 200) -> list[dict]:
    return db.query(
        "SELECT * FROM execution_logs WHERE task_id=? ORDER BY id ASC LIMIT ?",
        (task_id, limit),
    )
