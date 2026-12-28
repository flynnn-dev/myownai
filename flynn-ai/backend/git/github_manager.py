"""GitHub remote inspection and explicitly approved non-force Git pushes."""
from __future__ import annotations

import re
from typing import Any

from database import db
from git.repository_manager import get_status, is_git_repo, record_git_event, run_git, strip_url_creds
from workspace.manager import workspace_manager
from workspace.permission_manager import redact_secrets

_GH_RE = re.compile(r"github\.com[:/]([^/]+)/([^/\s]+?)(?:\.git)?$", re.IGNORECASE)


def inspect_remote(project_id: int) -> dict[str, Any]:
    st = get_status(project_id)
    remotes = st.get("remotes") or {}
    parsed = {}
    for name, url in remotes.items():
        clean = strip_url_creds(url)
        m = _GH_RE.search(clean)
        parsed[name] = {
            "url": clean,
            "provider": "github" if m else "git",
            "owner": m.group(1) if m else None,
            "repo": m.group(2) if m else None,
        }
    return {"is_repo": st["is_repo"], "remotes": parsed}


def push(
    project_id: int,
    *,
    remote: str = "origin",
    branch: str | None = None,
    approved: bool = False,
) -> dict[str, Any]:
    if not approved:
        raise PermissionError("Pushing to a remote repository requires explicit approval (approved=true).")
    root = workspace_manager.project_root(project_id)
    if not is_git_repo(root):
        raise RuntimeError("Project is not a Git repository.")

    st = get_status(project_id)
    target_branch = (branch or st.get("branch") or "").strip()
    if not target_branch:
        raise ValueError("Could not determine target branch for push.")
    clean_remote = (remote or "origin").strip()
    if clean_remote.startswith("-") or target_branch.startswith("-"):
        raise ValueError("Invalid remote or branch name.")

    proc = run_git(root, ["push", clean_remote, target_branch], timeout_s=60.0)
    out = redact_secrets((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip()
    if proc.returncode != 0:
        record_git_event(
            project_id,
            action="push_failed",
            branch=target_branch,
            message=f"push {clean_remote} {target_branch}",
            approved=True,
            result=out,
        )
        raise RuntimeError(out or "git push failed.")

    record_git_event(
        project_id,
        action="push",
        branch=target_branch,
        message=f"push {clean_remote} {target_branch}",
        approved=True,
        result=out,
    )
    db.audit("dev_git_push", project_id=project_id, remote=clean_remote, branch=target_branch)
    return {"pushed": True, "remote": clean_remote, "branch": target_branch, "output": out}
