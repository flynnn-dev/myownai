"""Directory tree browsing, folder creation, and safe file/folder renaming."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from database import db, utcnow
from workspace.change_tracker import record_change
from workspace.permission_manager import is_secret_path, resolve_workspace_path
from workspace.workspace_scanner import IGNORED_DIRS, detect_language


def list_tree(
    project_root: Path,
    *,
    max_depth: int = 5,
    max_entries: int = 600,
) -> list[dict[str, Any]]:
    """Build a sorted nested folder/file tree excluding ignored directories and secret contents."""
    root = project_root.resolve()
    count = 0

    def _walk(folder: Path, depth: int) -> list[dict[str, Any]]:
        nonlocal count
        if depth > max_depth or count >= max_entries:
            return []
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return []
        nodes: list[dict[str, Any]] = []
        for p in entries:
            if count >= max_entries:
                break
            if p.is_symlink():
                continue
            rel = str(p.relative_to(root)).replace("\\", "/")
            if p.is_dir():
                if p.name in IGNORED_DIRS:
                    continue
                count += 1
                nodes.append({
                    "name": p.name,
                    "path": rel,
                    "type": "directory",
                    "children": _walk(p, depth + 1),
                })
            else:
                if is_secret_path(rel):
                    # Surface filename only as redacted placeholder without exposing contents
                    count += 1
                    nodes.append({
                        "name": p.name,
                        "path": rel,
                        "type": "file",
                        "language": "Restricted",
                        "size_bytes": 0,
                        "restricted": True,
                    })
                    continue
                try:
                    size = p.stat().st_size
                except OSError:
                    size = 0
                count += 1
                nodes.append({
                    "name": p.name,
                    "path": rel,
                    "type": "file",
                    "language": detect_language(rel),
                    "size_bytes": size,
                    "restricted": False,
                })
        return nodes

    return _walk(root, 0)


def create_directory(project_root: Path, rel_path: str) -> dict[str, Any]:
    target = resolve_workspace_path(project_root, rel_path, allow_missing=True, allow_secret=False)
    norm = str(target.relative_to(project_root.resolve())).replace("\\", "/")
    target.mkdir(parents=True, exist_ok=True)
    db.audit("dev_folder_created", root=str(project_root), rel_path=norm)
    return {"rel_path": norm, "created": True}


def rename_path(
    project_id: int,
    project_root: Path,
    old_rel: str,
    new_rel: str,
    *,
    task_id: int | None = None,
) -> dict[str, Any]:
    src = resolve_workspace_path(project_root, old_rel, allow_missing=False, allow_secret=False)
    dst = resolve_workspace_path(project_root, new_rel, allow_missing=True, allow_secret=False)
    if dst.exists():
        raise FileExistsError(f"Destination already exists: '{new_rel}'.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    old_norm = str(src.relative_to(project_root.resolve())).replace("\\", "/")
    new_norm = str(dst.relative_to(project_root.resolve())).replace("\\", "/")
    src.rename(dst)

    now = utcnow()
    if dst.is_file():
        db.execute(
            "UPDATE project_files_index SET rel_path=?, language=?, updated_at=? WHERE project_id=? AND rel_path=?",
            (new_norm, detect_language(new_norm), now, project_id, old_norm),
        )
    record_change(
        project_id,
        task_id=task_id,
        rel_path=f"{old_norm} -> {new_norm}",
        change_type="rename",
        old_text="",
        new_text="",
        status="applied",
        approved=True,
    )
    db.execute("UPDATE projects SET last_activity=?, updated_at=? WHERE id=?", (now, now, project_id))
    db.audit("dev_path_renamed", project_id=project_id, old=old_norm, new=new_norm)
    return {"old_path": old_norm, "new_path": new_norm}
