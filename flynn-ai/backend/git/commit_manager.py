"""Explicitly approved Git staging & commit operations (excludes secret files)."""
from __future__ import annotations

from typing import Any

from database import db
from git.repository_manager import get_status, is_git_repo, record_git_event, run_git
from workspace.manager import workspace_manager
from workspace.permission_manager import is_secret_path, normalize_rel_path


def commit(
    project_id: int,
    message: str,
    *,
    files: list[str] | None = None,
    approved: bool = False,
) -> dict[str, Any]:
    if not approved:
        raise PermissionError("Committing changes to Git requires explicit approval (approved=true).")
    clean_msg = (message or "").strip()
    if not clean_msg:
        raise ValueError("Commit message is required.")

    root = workspace_manager.project_root(project_id)
    if not is_git_repo(root):
        raise RuntimeError("Project is not a Git repository.")

    staged_targets: list[str] = []
    if files:
        for f in files:
            norm = normalize_rel_path(f)
            if is_secret_path(norm):
                raise PermissionError(f"Refusing to stage secret file '{norm}'.")
            staged_targets.append(norm)
        add_proc = run_git(root, ["add", "--", *staged_targets])
    else:
        st = get_status(project_id)
        candidates = [f for f in sorted(set(st["modified"] + st["untracked"])) if not is_secret_path(f)]
        staged_targets = list(set(st["staged"] + candidates))
        if candidates:
            add_proc = run_git(root, ["add", "--", *candidates])
        else:
            add_proc = run_git(root, ["status"])

    if add_proc.returncode != 0:
        raise RuntimeError(add_proc.stderr.strip() or "git add failed.")

    c_proc = run_git(root, ["commit", "-m", clean_msg])
    if c_proc.returncode != 0:
        raise RuntimeError(c_proc.stderr.strip() or c_proc.stdout.strip() or "git commit failed.")

    h_proc = run_git(root, ["rev-parse", "HEAD"])
    commit_hash = h_proc.stdout.strip() if h_proc.returncode == 0 else None
    st_after = get_status(project_id)
    record_git_event(
        project_id,
        action="commit",
        branch=st_after["branch"],
        commit_hash=commit_hash,
        message=clean_msg,
        files=staged_targets,
        approved=True,
        result=c_proc.stdout.strip()[:1000],
    )
    db.audit("dev_git_commit", project_id=project_id, commit_hash=commit_hash, message=clean_msg[:120])
    return {
        "committed": True,
        "commit_hash": commit_hash,
        "branch": st_after["branch"],
        "files": staged_targets,
        "output": c_proc.stdout.strip(),
        "status": st_after,
    }
