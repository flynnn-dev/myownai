"""Project-isolated SQLite development memory with secret redaction."""
from __future__ import annotations

import json
from typing import Any

from database import db, utcnow
from workspace.permission_manager import redact_secrets


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def save_architecture(project_id: int, arch: dict[str, Any]) -> dict[str, Any]:
    now = utcnow()
    db.execute(
        "INSERT INTO project_architecture(project_id, summary, languages_json, frameworks_json, "
        "dependencies_json, entry_points_json, config_files_json, folder_structure_json, "
        "conventions_json, decisions_json, known_bugs_json, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(project_id) DO UPDATE SET summary=excluded.summary, languages_json=excluded.languages_json, "
        "frameworks_json=excluded.frameworks_json, dependencies_json=excluded.dependencies_json, "
        "entry_points_json=excluded.entry_points_json, config_files_json=excluded.config_files_json, "
        "folder_structure_json=excluded.folder_structure_json, conventions_json=excluded.conventions_json, "
        "decisions_json=excluded.decisions_json, known_bugs_json=excluded.known_bugs_json, "
        "updated_at=excluded.updated_at",
        (
            project_id,
            redact_secrets(str(arch.get("summary") or ""))[:4000],
            json.dumps(arch.get("languages") or []),
            json.dumps(arch.get("frameworks") or []),
            json.dumps(arch.get("dependencies") or {}),
            json.dumps(arch.get("entry_points") or []),
            json.dumps(arch.get("config_files") or []),
            json.dumps(arch.get("folder_structure") or []),
            json.dumps(arch.get("conventions") or []),
            json.dumps(arch.get("decisions") or []),
            json.dumps(arch.get("known_bugs") or []),
            now,
        ),
    )
    return get_architecture(project_id) or {}


def get_architecture(project_id: int) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM project_architecture WHERE project_id=?", (project_id,))
    if not row:
        return None
    return {
        "project_id": row["project_id"],
        "summary": redact_secrets(row["summary"]),
        "languages": _loads(row["languages_json"], []),
        "frameworks": _loads(row["frameworks_json"], []),
        "dependencies": _loads(row["dependencies_json"], {}),
        "entry_points": _loads(row["entry_points_json"], []),
        "config_files": _loads(row["config_files_json"], []),
        "folder_structure": _loads(row["folder_structure_json"], []),
        "conventions": _loads(row["conventions_json"], []),
        "decisions": _loads(row["decisions_json"], []),
        "known_bugs": _loads(row["known_bugs_json"], []),
        "updated_at": row["updated_at"],
    }


def set_preferences(project_id: int, values: dict[str, Any]) -> dict[str, Any]:
    now = utcnow()
    with db.transaction():
        for k, v in values.items():
            clean_key = str(k).strip()[:80]
            if not clean_key:
                continue
            low = clean_key.lower()
            if any(bad in low for bad in ("password", "api_key", "secret", "private_key", "token")):
                raise ValueError(f"Refusing to store sensitive key '{clean_key}' in project memory.")
            encoded = json.dumps(redact_secrets(v) if isinstance(v, str) else v)
            db.execute(
                "INSERT INTO development_preferences(project_id, key, value, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(project_id, key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (project_id, clean_key, encoded, now),
            )
    return get_preferences(project_id)


def get_preferences(project_id: int) -> dict[str, Any]:
    rows = db.query("SELECT key, value FROM development_preferences WHERE project_id=?", (project_id,))
    out: dict[str, Any] = {}
    for r in rows:
        out[r["key"]] = _loads(r["value"], r["value"])
    return out


def get_project_memory(project_id: int) -> dict[str, Any]:
    """Return strictly project-isolated memory snapshot (zero cross-project mixing)."""
    return {
        "project_id": project_id,
        "architecture": get_architecture(project_id),
        "preferences": get_preferences(project_id),
        "recent_tasks": db.query(
            "SELECT id, objective, task_type, status, created_at, updated_at FROM development_tasks "
            "WHERE project_id=? ORDER BY id DESC LIMIT 10",
            (project_id,),
        ),
        "recent_changes": db.query(
            "SELECT id, rel_path, change_type, status, created_at FROM code_changes "
            "WHERE project_id=? ORDER BY id DESC LIMIT 15",
            (project_id,),
        ),
        "recent_tests": db.query(
            "SELECT id, framework, status, passed_count, failed_count, summary, created_at FROM test_results "
            "WHERE project_id=? ORDER BY id DESC LIMIT 10",
            (project_id,),
        ),
        "recent_debug": db.query(
            "SELECT id, exception_type, root_cause, status, attempt_count, created_at FROM debugging_history "
            "WHERE project_id=? ORDER BY id DESC LIMIT 10",
            (project_id,),
        ),
        "recent_git": db.query(
            "SELECT id, action, branch, commit_hash, message, result, created_at FROM git_history "
            "WHERE project_id=? ORDER BY id DESC LIMIT 10",
            (project_id,),
        ),
    }
