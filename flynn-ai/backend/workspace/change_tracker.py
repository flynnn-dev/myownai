"""Unified diff computation and SQLite code change tracking."""
from __future__ import annotations

import difflib
import hashlib
from typing import Any

from database import db, utcnow
from workspace.permission_manager import redact_secrets


def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:32]


def build_diff(old_text: str, new_text: str, rel_path: str) -> str:
    old_lines = (old_text or "").splitlines(keepends=True)
    new_lines = (new_text or "").splitlines(keepends=True)
    diff = difflib.unified_diff(
        old_lines,
        new_lines,
        fromfile=f"a/{rel_path}",
        tofile=f"b/{rel_path}",
        n=3,
    )
    return redact_secrets("".join(diff))


def record_change(
    project_id: int,
    *,
    task_id: int | None = None,
    rel_path: str,
    change_type: str,
    old_text: str = "",
    new_text: str = "",
    status: str = "applied",
    approved: bool = True,
) -> dict[str, Any]:
    now = utcnow()
    diff_text = build_diff(old_text, new_text, rel_path)
    cur = db.execute(
        "INSERT INTO code_changes(project_id, task_id, rel_path, change_type, old_hash, new_hash, "
        "diff_text, status, approved, created_at, applied_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            project_id,
            task_id,
            rel_path,
            change_type,
            sha256_text(old_text) if old_text else None,
            sha256_text(new_text) if new_text else None,
            diff_text[:40000],
            status,
            1 if approved else 0,
            now,
            now if status == "applied" else None,
        ),
    )
    row = db.query_one("SELECT * FROM code_changes WHERE id=?", (cur.lastrowid,))
    if row:
        row["approved"] = bool(row["approved"])
    return row or {}


def list_changes(project_id: int, limit: int = 50) -> list[dict[str, Any]]:
    rows = db.query(
        "SELECT * FROM code_changes WHERE project_id=? ORDER BY id DESC LIMIT ?",
        (project_id, limit),
    )
    for r in rows:
        r["approved"] = bool(r["approved"])
    return rows


def get_change(change_id: int) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM code_changes WHERE id=?", (change_id,))
    if row:
        row["approved"] = bool(row["approved"])
    return row
