"""Git repository detection, status inspection, safe init & approved clone."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from browser.browser_security import validate_url
from config import config
from database import db, utcnow
from terminal.process_manager import restricted_env
from workspace.manager import workspace_manager
from workspace.permission_manager import redact_secrets

_CRED_IN_URL_RE = re.compile(r"(https?://)([^/@\s]+@)")


def strip_url_creds(url: str) -> str:
    return _CRED_IN_URL_RE.sub(r"\1", url or "")


def run_git(cwd: Path, args: list[str], *, timeout_s: float = 20.0) -> subprocess.CompletedProcess:
    git_exe = shutil.which("git")
    if not git_exe:
        raise FileNotFoundError("Git is not installed or not in PATH.")
    return subprocess.run(
        [git_exe, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        env=restricted_env(),
        shell=False,
    )


def record_git_event(
    project_id: int,
    *,
    action: str,
    branch: str | None = None,
    commit_hash: str | None = None,
    message: str = "",
    files: list[str] | None = None,
    approved: bool = True,
    result: str = "",
) -> None:
    db.execute(
        "INSERT INTO git_history(project_id, action, branch, commit_hash, message, files_json, approved, result, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            project_id,
            action,
            branch,
            commit_hash,
            redact_secrets(message)[:500],
            json.dumps(files or []),
            1 if approved else 0,
            redact_secrets(result)[:2000],
            utcnow(),
        ),
    )


def is_git_repo(root: Path) -> bool:
    if (root / ".git").exists():
        return True
    if not shutil.which("git"):
        return False
    try:
        proc = run_git(root, ["rev-parse", "--is-inside-work-tree"], timeout_s=5.0)
        return proc.returncode == 0 and proc.stdout.strip() == "true"
    except Exception:
        return False


def get_status(project_id: int) -> dict[str, Any]:
    root = workspace_manager.project_root(project_id)
    if not is_git_repo(root):
        return {
            "is_repo": False,
            "branch": None,
            "dirty": False,
            "staged": [],
            "modified": [],
            "untracked": [],
            "remotes": {},
            "recent_commits": [],
        }

    branch_proc = run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
    branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else "HEAD"
    if branch == "HEAD":
        sym = run_git(root, ["symbolic-ref", "--short", "HEAD"])
        if sym.returncode == 0 and sym.stdout.strip():
            branch = sym.stdout.strip()

    st_proc = run_git(root, ["status", "--porcelain=v1", "-uall"])
    staged: list[str] = []
    modified: list[str] = []
    untracked: list[str] = []
    if st_proc.returncode == 0:
        for line in st_proc.stdout.splitlines():
            if len(line) < 4:
                continue
            x, y = line[0], line[1]
            fname = line[3:].strip()
            if x == "?" and y == "?":
                untracked.append(fname)
            else:
                if x not in (" ", "?"):
                    staged.append(fname)
                if y not in (" ", "?"):
                    modified.append(fname)

    rem_proc = run_git(root, ["remote", "-v"])
    remotes: dict[str, str] = {}
    if rem_proc.returncode == 0:
        for line in rem_proc.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] not in remotes:
                remotes[parts[0]] = strip_url_creds(parts[1])

    log_proc = run_git(root, ["log", "-n", "12", "--pretty=format:%H|%h|%an|%ai|%s"])
    commits: list[dict[str, Any]] = []
    if log_proc.returncode == 0:
        for line in log_proc.stdout.splitlines():
            pieces = line.split("|", 4)
            if len(pieces) == 5:
                commits.append({
                    "hash": pieces[0],
                    "short_hash": pieces[1],
                    "author": pieces[2],
                    "date": pieces[3],
                    "message": pieces[4],
                })

    origin_url = remotes.get("origin")
    db.execute(
        "UPDATE projects SET git_branch=?, git_remote=?, updated_at=? WHERE id=?",
        (branch, origin_url, utcnow(), project_id),
    )

    return {
        "is_repo": True,
        "branch": branch,
        "dirty": bool(staged or modified or untracked),
        "staged": staged,
        "modified": modified,
        "untracked": untracked,
        "remotes": remotes,
        "recent_commits": commits,
    }


def init_repo(project_id: int, *, approved: bool = False) -> dict[str, Any]:
    if not approved:
        raise PermissionError("Initializing a Git repository requires explicit approval.")
    root = workspace_manager.project_root(project_id)
    proc = run_git(root, ["init"])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "git init failed")
    record_git_event(project_id, action="init", result=proc.stdout.strip(), approved=True)
    db.audit("dev_git_init", project_id=project_id)
    return get_status(project_id)


def clone_repo(url: str, *, name: str | None = None, approved: bool = False) -> dict[str, Any]:
    if not approved:
        raise PermissionError("Cloning a remote repository requires explicit approval.")
    clean_url = validate_url(url)
    repo_name = (name or Path(clean_url.rstrip("/")).stem or "cloned-repo").removesuffix(".git")
    target_parent = config.projects_root
    target_parent.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", repo_name.lower()).strip("-._") or "cloned-repo"
    target = target_parent / slug
    if target.exists():
        raise FileExistsError(f"Destination '{target}' already exists.")
    proc = run_git(target_parent, ["clone", clean_url, str(target)], timeout_s=120.0)
    if proc.returncode != 0:
        raise RuntimeError(redact_secrets(proc.stderr.strip() or "git clone failed"))
    return workspace_manager.register_project(target, name=repo_name, description=f"Cloned from {strip_url_creds(clean_url)}")
