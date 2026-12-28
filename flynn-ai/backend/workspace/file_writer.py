"""Atomic, syntax-validated workspace file creator & targeted editor."""
from __future__ import annotations

import ast
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from database import db, utcnow
from workspace.change_tracker import record_change, sha256_text
from workspace.permission_manager import resolve_workspace_path
from workspace.workspace_scanner import detect_language


def validate_syntax(rel_path: str, content: str) -> tuple[bool, str | None]:
    """Validate syntax for languages with built-in stdlib parsers."""
    suffix = Path(rel_path).suffix.lower()
    if suffix == ".py":
        try:
            ast.parse(content, filename=rel_path)
        except SyntaxError as exc:
            return False, f"Python syntax error at line {exc.lineno}: {exc.msg}"
    elif suffix == ".json":
        try:
            json.loads(content)
        except json.JSONDecodeError as exc:
            return False, f"JSON syntax error at line {exc.lineno}, col {exc.colno}: {exc.msg}"
    return True, None


def _atomic_write(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".flynn_tmp_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _upsert_index(project_id: int, rel_path: str, content: str) -> None:
    now = utcnow()
    db.execute(
        "INSERT INTO project_files_index(project_id, rel_path, language, size_bytes, sha256, is_entry_point, updated_at) "
        "VALUES (?, ?, ?, ?, ?, 0, ?) "
        "ON CONFLICT(project_id, rel_path) DO UPDATE SET language=excluded.language, "
        "size_bytes=excluded.size_bytes, sha256=excluded.sha256, updated_at=excluded.updated_at",
        (project_id, rel_path, detect_language(rel_path), len(content.encode("utf-8")), sha256_text(content), now),
    )
    db.execute("UPDATE projects SET last_activity=?, updated_at=? WHERE id=?", (now, now, project_id))


def create_file(
    project_id: int,
    project_root: Path,
    rel_path: str,
    content: str,
    *,
    overwrite: bool = False,
    task_id: int | None = None,
    approved: bool = True,
    validate: bool = True,
) -> dict[str, Any]:
    target = resolve_workspace_path(project_root, rel_path, allow_missing=True, allow_secret=False)
    norm = str(target.relative_to(project_root.resolve())).replace("\\", "/")

    old_text = ""
    change_type = "create"
    if target.exists():
        if not overwrite:
            raise FileExistsError(f"File '{norm}' already exists. Use update or pass overwrite=true.")
        old_text = target.read_text(encoding="utf-8", errors="replace")
        change_type = "update"

    if validate:
        ok, err = validate_syntax(norm, content)
        if not ok:
            raise ValueError(err)

    _atomic_write(target, content)
    _upsert_index(project_id, norm, content)
    change = record_change(
        project_id,
        task_id=task_id,
        rel_path=norm,
        change_type=change_type,
        old_text=old_text,
        new_text=content,
        status="applied",
        approved=approved,
    )
    db.audit("dev_file_created" if change_type == "create" else "dev_file_overwritten",
             project_id=project_id, rel_path=norm)
    return {
        "rel_path": norm,
        "change_type": change_type,
        "size_bytes": len(content.encode("utf-8")),
        "sha256": sha256_text(content),
        "diff": change.get("diff_text", ""),
        "change_id": change.get("id"),
    }


def update_file(
    project_id: int,
    project_root: Path,
    rel_path: str,
    new_content: str | None = None,
    *,
    target: str | None = None,
    replacement: str | None = None,
    task_id: int | None = None,
    approved: bool = True,
    validate: bool = True,
) -> dict[str, Any]:
    """Always reads the existing file before modifying, validates syntax, writes atomically & records diff."""
    fpath = resolve_workspace_path(project_root, rel_path, allow_missing=False, allow_secret=False)
    if not fpath.is_file():
        raise ValueError(f"Path is not a file: '{rel_path}'.")
    norm = str(fpath.relative_to(project_root.resolve())).replace("\\", "/")

    old_text = fpath.read_text(encoding="utf-8", errors="replace")
    if target is not None:
        if target not in old_text:
            raise ValueError(f"Target snippet not found in '{norm}'. File was not modified.")
        updated_text = old_text.replace(target, replacement or "", 1)
    elif new_content is not None:
        updated_text = new_content
    else:
        raise ValueError("Provide either 'new_content' or ('target' and 'replacement').")

    if validate:
        ok, err = validate_syntax(norm, updated_text)
        if not ok:
            raise ValueError(err)

    _atomic_write(fpath, updated_text)
    _upsert_index(project_id, norm, updated_text)
    change = record_change(
        project_id,
        task_id=task_id,
        rel_path=norm,
        change_type="update",
        old_text=old_text,
        new_text=updated_text,
        status="applied",
        approved=approved,
    )
    db.audit("dev_file_updated", project_id=project_id, rel_path=norm)
    return {
        "rel_path": norm,
        "change_type": "update",
        "size_bytes": len(updated_text.encode("utf-8")),
        "sha256": sha256_text(updated_text),
        "diff": change.get("diff_text", ""),
        "change_id": change.get("id"),
    }
