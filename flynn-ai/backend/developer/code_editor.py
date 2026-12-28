"""Safe Git-checkpointed code editor wrapper for AI-proposed changes."""
from __future__ import annotations

from typing import Any

from git.branch_manager import create_checkpoint
from workspace.manager import workspace_manager


def apply_file_change(
    project_id: int,
    spec: dict[str, Any],
    *,
    task_id: int | None = None,
    checkpoint: bool = True,
) -> dict[str, Any]:
    rel_path = str(spec.get("rel_path") or "").strip()
    if not rel_path:
        raise ValueError("File change spec is missing rel_path.")
    if checkpoint:
        create_checkpoint(project_id, label=f"task-{task_id or 'edit'}")

    change_type = str(spec.get("change_type") or "create").lower()
    if change_type == "update" and spec.get("target") is not None:
        return workspace_manager.update_file(
            project_id,
            rel_path,
            target=str(spec["target"]),
            replacement=str(spec.get("replacement") or ""),
            task_id=task_id,
        )
    content = spec.get("content")
    if content is None:
        raise ValueError(f"File change spec for '{rel_path}' is missing content.")
    if change_type == "update":
        return workspace_manager.update_file(project_id, rel_path, new_content=str(content), task_id=task_id)
    return workspace_manager.create_file(project_id, rel_path, str(content), overwrite=True, task_id=task_id)
