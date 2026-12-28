"""Generates approval-gated targeted fix proposals & stores them in debugging_history."""
from __future__ import annotations

import json
from typing import Any

from ai.provider import ProviderManager
from database import db, utcnow
from debugger.error_analyzer import analyze_error_context
from debugger.root_cause import diagnose_root_cause
from workspace.change_tracker import build_diff
from workspace.file_reader import read_file
from workspace.manager import workspace_manager


def _hydrate(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    for field, target, default in (
        ("affected_files_json", "affected_files", []),
        ("proposed_fix_json", "proposed_fix", {}),
    ):
        raw = out.pop(field, None)
        try:
            out[target] = json.loads(raw) if raw else default
        except Exception:
            out[target] = default
    return out


async def analyze_and_propose(
    manager: ProviderManager | None,
    project_id: int,
    *,
    error_text: str | None = None,
    objective: str = "Diagnose and propose a safe targeted fix.",
    target_files: list[str] | None = None,
    task_id: int | None = None,
) -> dict[str, Any]:
    root = workspace_manager.project_root(project_id)
    ctx = analyze_error_context(root, error_text=error_text, target_files=target_files)
    diag = await diagnose_root_cause(manager, objective=objective, context=ctx)

    patch = diag.get("proposed_patch") or {}
    diff_preview = ""
    rel = str(patch.get("rel_path") or "").strip()
    target = str(patch.get("target") or "")
    replacement = str(patch.get("replacement") or "")
    if rel and target:
        try:
            existing = read_file(root, rel, redact=False)
            if target in existing["content"]:
                candidate = existing["content"].replace(target, replacement, 1)
                diff_preview = build_diff(existing["content"], candidate, rel)
        except Exception:
            diff_preview = ""

    proposed_fix = {
        "fix_summary": diag.get("fix_summary", ""),
        "rel_path": rel,
        "target": target,
        "replacement": replacement,
        "diff_text": diff_preview,
        "confidence": diag.get("confidence", 0.5),
    }

    status = "waiting_approval" if (rel and target) else "analyzed"
    now = utcnow()
    summary = (error_text or ctx["exception_message"] or objective)[:400]
    cur = db.execute(
        "INSERT INTO debugging_history(project_id, task_id, error_summary, exception_type, root_cause, "
        "affected_files_json, proposed_fix_json, attempt_count, status, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)",
        (
            project_id,
            task_id,
            summary,
            diag["exception_type"],
            diag["root_cause"],
            json.dumps(diag.get("affected_files") or []),
            json.dumps(proposed_fix),
            status,
            now,
            now,
        ),
    )
    db.audit("dev_debug_analyzed", project_id=project_id, debug_id=cur.lastrowid, exception=diag["exception_type"])
    return _hydrate(db.query_one("SELECT * FROM debugging_history WHERE id=?", (cur.lastrowid,))) or {}
