"""Developer-layer wrapper for the Intelligent Debugging Engine."""
from __future__ import annotations

from typing import Any

from ai.provider import ProviderManager
from debugger.fix_generator import analyze_and_propose
from debugger.regression_checker import apply_approved_fix, list_debug_history


async def diagnose_error(
    manager: ProviderManager | None,
    project_id: int,
    *,
    error_text: str | None = None,
    objective: str = "Diagnose and propose a safe fix.",
    target_files: list[str] | None = None,
    task_id: int | None = None,
) -> dict[str, Any]:
    return await analyze_and_propose(
        manager,
        project_id,
        error_text=error_text,
        objective=objective,
        target_files=target_files,
        task_id=task_id,
    )


def apply_fix(
    debug_id: int,
    *,
    approved: bool = False,
    patch_override: dict[str, str] | None = None,
    run_verification: bool = True,
) -> dict[str, Any]:
    return apply_approved_fix(
        debug_id,
        approved=approved,
        patch_override=patch_override,
        run_verification=run_verification,
    )


def history(project_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
    return list_debug_history(project_id=project_id, limit=limit)
