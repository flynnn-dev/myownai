"""Git branch listing, creation & non-destructive checkpoint snapshots."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from database import db
from git.repository_manager import get_status, is_git_repo, record_git_event, run_git
from workspace.manager import workspace_manager

_BRANCH_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._/-]{0,80}$")


def _validate_branch_name(name: str) -> str:
    clean = (name or "").strip()
    if not _BRANCH_NAME_RE.match(clean) or ".." in clean or clean.endswith("/"):
        raise ValueError(f"Invalid Git branch name: '{name}'.")
    return clean


def list_branches(project_id: int) -> dict[str, Any]:
    root = workspace_manager.project_root(project_id)
    if not is_git_repo(root):
        return {"is_repo": False, "current": None, "branches": []}
    proc = run_git(root, ["branch", "--format=%(HEAD)|%(refname:short)"])
    current = None
    branches = []
    if proc.returncode == 0:
        for line in proc.stdout.splitlines():
            parts = line.split("|", 1)
            if len(parts) == 2:
                is_cur = parts[0].strip() == "*"
                bname = parts[1].strip()
                if is_cur:
                    current = bname
                branches.append({"name": bname, "current": is_cur})
    return {"is_repo": True, "current": current, "branches": branches}


def create_branch(
    project_id: int,
    branch_name: str,
    *,
    checkout: bool = True,
    approved: bool = True,
) -> dict[str, Any]:
    if not approved:
        raise PermissionError("Creating a Git branch requires approval.")
    clean = _validate_branch_name(branch_name)
    root = workspace_manager.project_root(project_id)
    if not is_git_repo(root):
        raise RuntimeError("Project is not a Git repository.")

    args = ["checkout", "-b", clean] if checkout else ["branch", clean]
    proc = run_git(root, args)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "Failed to create branch.")
    record_git_event(
        project_id,
        action="branch_created",
        branch=clean,
        message=f"Created branch {clean} (checkout={checkout})",
        approved=True,
        result=proc.stdout.strip() or proc.stderr.strip(),
    )
    db.audit("dev_git_branch_created", project_id=project_id, branch=clean)
    return get_status(project_id)


def create_checkpoint(project_id: int, label: str = "flynn-checkpoint") -> dict[str, Any]:
    """Record a non-destructive checkpoint snapshot WITHOUT altering uncommitted user files."""
    root = workspace_manager.project_root(project_id)
    if not is_git_repo(root):
        return {"created": False, "reason": "Not a Git repository.", "snapshot_hash": None, "dirty_files": []}

    st = get_status(project_id)
    dirty_files = sorted(set(st["staged"] + st["modified"] + st["untracked"]))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    msg = f"{label}-{stamp}"

    snapshot_hash = None
    if st["staged"] or st["modified"]:
        # `git stash create` creates a commit object without touching the working tree or stash stack
        proc = run_git(root, ["stash", "create", msg])
        if proc.returncode == 0 and proc.stdout.strip():
            snapshot_hash = proc.stdout.strip()
    else:
        head_proc = run_git(root, ["rev-parse", "HEAD"])
        if head_proc.returncode == 0:
            snapshot_hash = head_proc.stdout.strip()

    record_git_event(
        project_id,
        action="checkpoint",
        branch=st["branch"],
        commit_hash=snapshot_hash,
        message=msg,
        files=dirty_files,
        approved=True,
        result=f"Non-destructive checkpoint recorded ({len(dirty_files)} dirty file(s) preserved).",
    )
    db.audit("dev_git_checkpoint", project_id=project_id, hash=snapshot_hash, dirty=len(dirty_files))
    return {
        "created": True,
        "branch": st["branch"],
        "snapshot_hash": snapshot_hash,
        "dirty_files": dirty_files,
        "label": msg,
    }
