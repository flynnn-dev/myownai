"""Approved automation workspace registry & strict path security guard."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from config import config
from database import db, utcnow
from workspace.permission_manager import _blocked_system_roots, is_secret_path


def list_workspaces() -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM workspaces ORDER BY id DESC")
    db_paths = {Path(r["path"]).resolve() for r in rows}
    out: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        item["read_only"] = bool(item["read_only"])
        item["approved"] = bool(item["approved"])
        item["exists"] = Path(item["path"]).is_dir()
        item["source"] = "registered"
        out.append(item)
    for idx, p in enumerate(config.automation_workspaces, start=1):
        rp = p.resolve()
        if rp not in db_paths:
            out.append({
                "id": -idx,
                "name": rp.name or str(rp),
                "path": str(rp),
                "kind": "default",
                "read_only": False,
                "approved": True,
                "exists": rp.is_dir(),
                "source": "config",
                "created_at": "",
                "updated_at": "",
            })
    return out


def add_workspace(path_str: str, *, name: str | None = None, kind: str = "automation", read_only: bool = False) -> dict[str, Any]:
    raw = str(path_str or "").strip()
    if not raw:
        raise ValueError("Workspace path is required.")
    resolved = Path(raw).expanduser().resolve()
    if resolved == resolved.parent:
        raise PermissionError(f"Drive root '{resolved}' cannot be approved as an automation workspace.")
    for sys_root in _blocked_system_roots():
        if resolved == sys_root or sys_root in resolved.parents:
            raise PermissionError(f"System directory '{resolved}' cannot be approved as a workspace.")
    resolved.mkdir(parents=True, exist_ok=True)
    now = utcnow()
    existing = db.query_one("SELECT * FROM workspaces WHERE path=?", (str(resolved),))
    ws_name = (name or resolved.name).strip()[:100]
    if existing:
        db.execute(
            "UPDATE workspaces SET name=?, kind=?, read_only=?, approved=1, updated_at=? WHERE id=?",
            (ws_name, kind, 1 if read_only else 0, now, existing["id"]),
        )
        row = db.query_one("SELECT * FROM workspaces WHERE id=?", (existing["id"],))
    else:
        cur = db.execute(
            "INSERT INTO workspaces(name, path, kind, read_only, approved, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 1, ?, ?)",
            (ws_name, str(resolved), kind, 1 if read_only else 0, now, now),
        )
        row = db.query_one("SELECT * FROM workspaces WHERE id=?", (cur.lastrowid,))
    db.audit("automation_workspace_added", path=str(resolved), name=ws_name)
    assert row is not None
    out = dict(row)
    out["read_only"] = bool(out["read_only"])
    out["approved"] = bool(out["approved"])
    out["exists"] = resolved.is_dir()
    out["source"] = "registered"
    return out


def remove_workspace(workspace_id: int) -> bool:
    if workspace_id <= 0:
        raise ValueError("Default configured workspaces can only be changed via FLYNN_AUTOMATION_WORKSPACES.")
    row = db.query_one("SELECT * FROM workspaces WHERE id=?", (workspace_id,))
    if not row:
        raise KeyError(f"Workspace #{workspace_id} not found.")
    db.execute("DELETE FROM workspaces WHERE id=?", (workspace_id,))
    db.audit("automation_workspace_removed", workspace_id=workspace_id, path=row["path"])
    return True


def approved_roots() -> list[tuple[Path, bool]]:
    """Return deduplicated list of (resolved_root_path, read_only)."""
    seen: set[Path] = set()
    roots: list[tuple[Path, bool]] = []
    for r in db.query("SELECT path, read_only FROM workspaces WHERE approved=1"):
        p = Path(r["path"]).resolve()
        if p not in seen:
            seen.add(p)
            roots.append((p, bool(r["read_only"])))
    for p in config.automation_workspaces:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            roots.append((rp, False))
    return roots


def resolve_approved_path(
    path_str: str | Path,
    *,
    allow_missing: bool = False,
    require_writable: bool = False,
    allow_secret: bool = False,
) -> Path:
    """Validate that a target file/folder lives strictly inside an approved workspace."""
    raw = str(path_str or "").strip()
    if not raw or "\x00" in raw:
        raise PermissionError("Invalid file path.")
    if ".." in raw.replace("\\", "/").split("/"):
        raise PermissionError(f"Path traversal ('..') is blocked: '{raw}'.")

    # Resolve friendly aliases (downloads, desktop, documents, sandbox)
    low = raw.lower()
    if low == "downloads":
        candidate = Path.home() / "Downloads"
    elif low == "desktop":
        candidate = Path.home() / "Desktop"
    elif low == "documents":
        candidate = Path.home() / "Documents"
    elif low in ("sandbox", "automation_sandbox"):
        candidate = config.automation_workspaces[0]
        candidate.mkdir(parents=True, exist_ok=True)
    else:
        candidate = Path(raw).expanduser()

    # Check symlink on candidate itself before resolving
    if candidate.is_symlink():
        raise PermissionError(f"Symbolic link access is blocked: '{raw}'.")

    resolved = candidate.resolve()
    if resolved == resolved.parent:
        raise PermissionError(f"Access to drive root '{resolved}' is forbidden.")
    for sys_root in _blocked_system_roots():
        if resolved == sys_root or sys_root in resolved.parents:
            raise PermissionError(f"Access to system directory '{resolved}' is forbidden.")

    # Verify residency inside an explicitly approved workspace
    matched_root: tuple[Path, bool] | None = None
    for root, read_only in approved_roots():
        if resolved == root or root in resolved.parents:
            matched_root = (root, read_only)
            break
    if matched_root is None:
        raise PermissionError(
            f"Path '{resolved}' is outside approved automation workspaces. Register the folder first."
        )
    if require_writable and matched_root[1]:
        raise PermissionError(f"Workspace '{matched_root[0]}' is read-only.")

    # Check intermediate segments inside the workspace for symlinks
    root_path = matched_root[0]
    cur = root_path
    try:
        rel_parts = resolved.relative_to(root_path).parts
    except ValueError as exc:
        raise PermissionError(f"Path '{resolved}' escapes workspace '{root_path}'.") from exc
    for part in rel_parts:
        cur = cur / part
        if cur.is_symlink():
            raise PermissionError(f"Symbolic link segment blocked: '{part}'.")

    if not allow_secret and is_secret_path(resolved):
        raise PermissionError(f"Access to secret/credential file '{resolved.name}' is blocked.")

    if not allow_missing and not resolved.exists():
        raise FileNotFoundError(f"Path does not exist: '{resolved}'.")

    return resolved
