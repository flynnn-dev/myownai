"""AutomationHistory: SQLite persistence for tasks, executions, logs & approval requests."""
from __future__ import annotations

import json
import uuid
from typing import Any

from database import db, utcnow


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _hydrate_task(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["plan"] = _loads(out.pop("plan_json", "{}"), {})
    out["steps"] = _loads(out.pop("steps_json", "[]"), [])
    out["approvals"] = list_approvals(out["id"])
    return out


def create_task(
    *,
    instruction: str,
    summary: str,
    status: str,
    risk_level: str,
    plan: dict[str, Any],
    steps: list[dict[str, Any]],
    explanation: str = "",
    conversation_id: int | None = None,
) -> dict[str, Any]:
    now = utcnow()
    uid = f"auto-{uuid.uuid4().hex[:10]}"
    cur = db.execute(
        "INSERT INTO automation_tasks(task_uid, conversation_id, instruction, summary, status, risk_level, "
        "plan_json, steps_json, current_step_index, total_steps, progress_percent, explanation, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 0, ?, ?, ?)",
        (
            uid,
            conversation_id,
            instruction[:3000],
            summary[:1000],
            status,
            risk_level,
            json.dumps(plan),
            json.dumps(steps),
            len(steps),
            explanation[:2000],
            now,
            now,
        ),
    )
    return get_task(int(cur.lastrowid)) or {}


def get_task(task_id: int) -> dict[str, Any] | None:
    return _hydrate_task(db.query_one("SELECT * FROM automation_tasks WHERE id=?", (task_id,)))


def list_tasks(limit: int = 30) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM automation_tasks ORDER BY id DESC LIMIT ?", (limit,))
    return [_hydrate_task(r) for r in rows if r]  # type: ignore[misc]


def update_task(task_id: int, **fields: Any) -> dict[str, Any]:
    allowed = {"summary", "status", "steps_json", "current_step_index", "progress_percent", "result_summary", "error"}
    sets = []
    vals: list[Any] = []
    for k, v in fields.items():
        if k in allowed:
            sets.append(f"{k}=?")
            vals.append(v)
    if sets:
        sets.append("updated_at=?")
        vals.append(utcnow())
        vals.append(task_id)
        db.execute(f"UPDATE automation_tasks SET {', '.join(sets)} WHERE id=?", tuple(vals))
    return get_task(task_id) or {}


def create_approval(
    *,
    task_id: int,
    action_type: str,
    params: dict[str, Any],
    params_hash: str,
    risk_level: str,
    consequence: str,
    preview: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = utcnow()
    uid = f"apr-{uuid.uuid4().hex[:10]}"
    cur = db.execute(
        "INSERT INTO approval_requests(request_uid, task_id, action_type, params_json, params_hash, "
        "risk_level, consequence, preview_json, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)",
        (uid, task_id, action_type, json.dumps(params), params_hash, risk_level, consequence[:500], json.dumps(preview or {}), now),
    )
    return _hydrate_approval(db.query_one("SELECT * FROM approval_requests WHERE id=?", (cur.lastrowid,))) or {}


def _hydrate_approval(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["params"] = _loads(out.pop("params_json", "{}"), {})
    out["preview"] = _loads(out.pop("preview_json", "{}"), {})
    return out


def list_approvals(task_id: int) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM approval_requests WHERE task_id=? ORDER BY id", (task_id,))
    return [_hydrate_approval(r) for r in rows if r]  # type: ignore[misc]


def decide_approvals(task_id: int, status: str) -> None:
    db.execute(
        "UPDATE approval_requests SET status=?, decided_at=? WHERE task_id=? AND status='PENDING'",
        (status, utcnow(), task_id),
    )


def create_execution(
    *,
    task_id: int | None = None,
    workflow_id: int | None = None,
    scheduled_task_id: int | None = None,
    trigger_source: str = "manual",
) -> int:
    cur = db.execute(
        "INSERT INTO automation_executions(task_id, workflow_id, scheduled_task_id, trigger_source, status, started_at) "
        "VALUES (?, ?, ?, ?, 'RUNNING', ?)",
        (task_id, workflow_id, scheduled_task_id, trigger_source, utcnow()),
    )
    return int(cur.lastrowid)


def finish_execution(
    execution_id: int,
    *,
    status: str,
    duration_ms: int,
    summary: str = "",
    undo_manifest: list[dict[str, Any]] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    db.execute(
        "UPDATE automation_executions SET status=?, finished_at=?, duration_ms=?, summary=?, "
        "undo_manifest_json=?, error=? WHERE id=?",
        (status, utcnow(), duration_ms, summary[:1500], json.dumps(undo_manifest or []), error, execution_id),
    )
    return get_execution(execution_id) or {}


def get_execution(execution_id: int) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM automation_executions WHERE id=?", (execution_id,))
    if not row:
        return None
    out = dict(row)
    out["undo_manifest"] = _loads(out.pop("undo_manifest_json", "[]"), [])
    return out


def log_event(
    *,
    task_id: int | None,
    execution_id: int | None = None,
    step_index: int | None = None,
    action: str,
    level: str = "info",
    status: str = "ok",
    approval_status: str = "not_required",
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cur = db.execute(
        "INSERT INTO automation_logs(task_id, execution_id, step_index, action, level, status, "
        "approval_status, message, details_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (task_id, execution_id, step_index, action[:100], level, status, approval_status, message[:1000], json.dumps(details or {}), utcnow()),
    )
    row = db.query_one("SELECT * FROM automation_logs WHERE id=?", (cur.lastrowid,))
    if row:
        row["details"] = _loads(row.pop("details_json", "{}"), {})
    return row or {}


def list_logs(*, task_id: int | None = None, limit: int = 100) -> list[dict[str, Any]]:
    if task_id is not None:
        rows = db.query("SELECT * FROM automation_logs WHERE task_id=? ORDER BY id DESC LIMIT ?", (task_id, limit))
    else:
        rows = db.query("SELECT * FROM automation_logs ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        r["details"] = _loads(r.pop("details_json", "{}"), {})
    return rows
