"""Applies approved debugging patches with Git checkpointing, test verification & retry caps."""
from __future__ import annotations

import json
from typing import Any

from config import config
from database import db, utcnow
from debugger.fix_generator import _hydrate
from git.branch_manager import create_checkpoint
from testing.test_manager import run_tests
from workspace.manager import workspace_manager


def list_debug_history(project_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
    if project_id is not None:
        rows = db.query("SELECT * FROM debugging_history WHERE project_id=? ORDER BY id DESC LIMIT ?", (project_id, limit))
    else:
        rows = db.query("SELECT * FROM debugging_history ORDER BY id DESC LIMIT ?", (limit,))
    return [_hydrate(r) for r in rows if r]  # type: ignore[misc]


def apply_approved_fix(
    debug_id: int,
    *,
    approved: bool = False,
    patch_override: dict[str, str] | None = None,
    run_verification: bool = True,
) -> dict[str, Any]:
    if not approved:
        raise PermissionError("Applying a debugging patch requires explicit approval (approved=true).")

    row = db.query_one("SELECT * FROM debugging_history WHERE id=?", (debug_id,))
    if not row:
        raise KeyError(f"Debug session #{debug_id} not found.")
    rec = _hydrate(row) or {}
    project_id = int(rec["project_id"])
    attempts = int(rec.get("attempt_count") or 0)
    if attempts >= config.dev_max_debug_retries:
        raise RuntimeError(
            f"Maximum automatic debug retries ({config.dev_max_debug_retries}) reached for session #{debug_id}. "
            "Review remaining errors manually before trying again."
        )

    fix = patch_override if patch_override else (rec.get("proposed_fix") or {})
    rel_path = str(fix.get("rel_path") or "").strip()
    target = fix.get("target")
    replacement = fix.get("replacement", "")
    new_content = fix.get("new_content")
    if not rel_path or (target is None and new_content is None):
        raise ValueError("Debug session has no concrete file patch to apply.")

    # Non-destructive Git checkpoint before applying patch
    checkpoint = create_checkpoint(project_id, label=f"debug-{debug_id}")

    update_res = workspace_manager.update_file(
        project_id,
        rel_path,
        new_content=new_content,
        target=target if new_content is None else None,
        replacement=replacement,
        task_id=rec.get("task_id"),
    )

    verification_status = "unverified"
    test_summary = None
    if run_verification:
        tr = run_tests(project_id, scope="all", task_id=rec.get("task_id"))
        verification_status = tr["overall_status"]
        test_summary = {
            "overall_status": tr["overall_status"],
            "passed_count": tr["passed_count"],
            "failed_count": tr["failed_count"],
            "skipped_count": tr["skipped_count"],
        }

    new_status = "fixed" if verification_status == "passed" else ("unresolved" if verification_status == "failed" else "applied")
    now = utcnow()
    db.execute(
        "UPDATE debugging_history SET attempt_count=?, status=?, verification_result=?, updated_at=? WHERE id=?",
        (
            attempts + 1,
            new_status,
            json.dumps({"checkpoint": checkpoint, "change": update_res, "tests": test_summary}),
            now,
            debug_id,
        ),
    )
    db.audit("dev_debug_patch_applied", project_id=project_id, debug_id=debug_id, status=new_status, file=rel_path)
    updated = _hydrate(db.query_one("SELECT * FROM debugging_history WHERE id=?", (debug_id,))) or {}
    updated["applied_change"] = update_res
    updated["checkpoint"] = checkpoint
    updated["verification"] = test_summary
    return updated
