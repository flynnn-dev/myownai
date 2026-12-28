"""SQLite persistence helpers for controlled terminal command history."""
from __future__ import annotations

import json
from typing import Any

from database import db, utcnow


def _hydrate(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    out["approved"] = bool(out["approved"])
    raw = out.pop("argv_json", "[]")
    try:
        out["argv"] = json.loads(raw)
    except Exception:
        out["argv"] = []
    return out


def insert_command(
    *,
    project_id: int,
    task_id: int | None,
    command_id: str,
    argv: list[str],
    display: str,
    cwd: str,
    risk_level: int,
    approved: bool,
    status: str,
    stderr: str = "",
) -> dict[str, Any]:
    now = utcnow()
    db.execute(
        "INSERT INTO command_history(project_id, task_id, command_id, argv_json, command_display, cwd, "
        "risk_level, approved, status, stderr, created_at, finished_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            project_id,
            task_id,
            command_id,
            json.dumps(argv),
            display[:1000],
            cwd,
            risk_level,
            1 if approved else 0,
            status,
            stderr[:5000],
            now,
            now if status in ("blocked", "cancelled", "failed") else None,
        ),
    )
    return get_command(command_id) or {}


def finish_command(
    command_id: str,
    *,
    status: str,
    exit_code: int | None,
    stdout: str,
    stderr: str,
    duration_ms: int,
) -> dict[str, Any]:
    now = utcnow()
    db.execute(
        "UPDATE command_history SET status=?, exit_code=?, stdout=?, stderr=?, duration_ms=?, finished_at=? "
        "WHERE command_id=?",
        (status, exit_code, stdout[:200000], stderr[:200000], duration_ms, now, command_id),
    )
    return get_command(command_id) or {}


def get_command(command_id: str) -> dict[str, Any] | None:
    return _hydrate(db.query_one("SELECT * FROM command_history WHERE command_id=?", (command_id,)))


def list_history(project_id: int | None = None, limit: int = 40) -> list[dict[str, Any]]:
    if project_id is not None:
        rows = db.query(
            "SELECT * FROM command_history WHERE project_id=? ORDER BY id DESC LIMIT ?",
            (project_id, limit),
        )
    else:
        rows = db.query("SELECT * FROM command_history ORDER BY id DESC LIMIT ?", (limit,))
    return [_hydrate(r) for r in rows if r]  # type: ignore[misc]
