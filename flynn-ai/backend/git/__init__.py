"""Stage 4 Git & GitHub Integration package."""
from git.branch_manager import create_branch, create_checkpoint, list_branches
from git.commit_manager import commit
from git.diff_manager import get_commit_history, get_diff
from git.github_manager import inspect_remote, push
from git.repository_manager import clone_repo, get_status, init_repo, is_git_repo

__all__ = [
    "is_git_repo",
    "get_status",
    "init_repo",
    "clone_repo",
    "list_branches",
    "create_branch",
    "create_checkpoint",
    "get_diff",
    "get_commit_history",
    "commit",
    "inspect_remote",
    "push",
]
