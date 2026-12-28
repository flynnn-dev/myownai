"""Git diff and commit history readers."""
from __future__ import annotations

from typing import Any

from git.repository_manager import is_git_repo, run_git
from workspace.manager import workspace_manager
from workspace.permission_manager import normalize_rel_path, redact_secrets


def get_diff(
    project_id: int,
    *,
    staged: bool = False,
    rel_path: str | None = None,
) -> dict[str, Any]:
    root = workspace_manager.project_root(project_id)
    if not is_git_repo(root):
        return {"is_repo": False, "staged": staged, "rel_path": rel_path, "diff": "", "files_changed": 0}

    args = ["diff"]
    if staged:
        args.append("--cached")
    if rel_path:
        norm = normalize_rel_path(rel_path)
        args.extend(["--", norm])
    else:
        norm = None

    proc = run_git(root, args)
    diff_text = redact_secrets(proc.stdout or "")
    files_changed = sum(1 for line in diff_text.splitlines() if line.startswith("diff --git "))
    return {
        "is_repo": True,
        "staged": staged,
        "rel_path": norm,
        "diff": diff_text[:80000],
        "files_changed": files_changed,
    }


def get_commit_history(project_id: int, limit: int = 20) -> list[dict[str, Any]]:
    root = workspace_manager.project_root(project_id)
    if not is_git_repo(root):
        return []
    proc = run_git(root, ["log", f"-n{max(1, min(limit, 100))}", "--pretty=format:%H|%h|%an|%ai|%s"])
    if proc.returncode != 0:
        return []
    out = []
    for line in proc.stdout.splitlines():
        parts = line.split("|", 4)
        if len(parts) == 5:
            out.append({
                "hash": parts[0],
                "short_hash": parts[1],
                "author": parts[2],
                "date": parts[3],
                "message": parts[4],
            })
    return out
