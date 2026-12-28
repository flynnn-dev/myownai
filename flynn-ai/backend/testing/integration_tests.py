"""Integration test suite discovery and execution."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from terminal.command_manager import command_manager
from testing.test_report import parse_test_output, save_test_result


def run_integration_suite(
    project_id: int,
    project_root: Path,
    *,
    task_id: int | None = None,
) -> dict[str, Any]:
    """Run integration tests if a dedicated tests/integration directory exists."""
    integ_dir = project_root / "tests" / "integration"
    if not integ_dir.is_dir():
        return save_test_result(
            project_id,
            task_id=task_id,
            framework="integration",
            command="none",
            status="skipped",
            passed_count=0,
            failed_count=0,
            skipped_count=0,
            duration_ms=0,
            output="No tests/integration directory detected in project.",
            summary="No integration test suite found.",
        )

    py_files = list(integ_dir.rglob("test_*.py"))
    if py_files:
        argv = ["python", "-m", "unittest", "discover", "-s", "tests/integration", "-v"]
        cmd_rec = command_manager.execute(project_id, argv, approved=True, task_id=task_id)
        parsed = parse_test_output("unittest-integration", cmd_rec.get("stdout", ""), cmd_rec.get("stderr", ""), cmd_rec.get("exit_code"))
        return save_test_result(
            project_id,
            task_id=task_id,
            framework="unittest-integration",
            command=" ".join(argv),
            status=parsed["status"],
            passed_count=parsed["passed_count"],
            failed_count=parsed["failed_count"],
            skipped_count=parsed["skipped_count"],
            duration_ms=cmd_rec.get("duration_ms", 0),
            output=parsed["output"],
            summary=parsed["summary"],
        )

    return save_test_result(
        project_id,
        task_id=task_id,
        framework="integration",
        command="none",
        status="skipped",
        passed_count=0,
        failed_count=0,
        skipped_count=0,
        duration_ms=0,
        output="Integration directory exists but no supported test_*.py files were found.",
        summary="No executable integration tests detected.",
    )
