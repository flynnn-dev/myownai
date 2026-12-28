"""Developer-layer wrapper for automated test & build validation."""
from __future__ import annotations

from typing import Any

from testing.test_manager import detect_frameworks, list_test_history, run_tests
from workspace.manager import workspace_manager


def run_project_tests(
    project_id: int,
    *,
    framework: str | None = None,
    scope: str = "all",
    task_id: int | None = None,
) -> dict[str, Any]:
    return run_tests(project_id, framework=framework, scope=scope, task_id=task_id)


def detected_frameworks(project_id: int) -> list[str]:
    return detect_frameworks(workspace_manager.project_root(project_id))


def history(project_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
    return list_test_history(project_id=project_id, limit=limit)
