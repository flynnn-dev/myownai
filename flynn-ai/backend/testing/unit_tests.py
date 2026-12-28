"""Unit test execution helpers across Python, JavaScript/TS, PHP/Laravel & .NET."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from terminal.command_manager import command_manager
from testing.test_report import parse_test_output, save_test_result


def run_unit_suite(
    project_id: int,
    project_root: Path,
    framework: str,
    *,
    task_id: int | None = None,
) -> dict[str, Any]:
    fw = framework.lower()
    if fw == "pytest":
        argv = ["pytest", "-q"]
    elif fw == "unittest":
        test_dir = "tests" if (project_root / "tests").is_dir() else "."
        argv = ["python", "-m", "unittest", "discover", "-s", test_dir, "-v"]
    elif fw == "vitest":
        argv = ["npx", "vitest", "run"]
    elif fw == "jest":
        argv = ["npx", "jest", "--ci"]
    elif fw == "npm-test":
        argv = ["npm", "run", "test"]
    elif fw in ("laravel", "phpunit", "pest"):
        if not shutil.which("php"):
            return save_test_result(
                project_id,
                task_id=task_id,
                framework=framework,
                command="php artisan test",
                status="skipped",
                passed_count=0,
                failed_count=0,
                skipped_count=1,
                duration_ms=0,
                output="PHP is not installed in PATH.",
                summary="PHP not installed; cannot execute PHP tests.",
            )
        argv = ["php", "artisan", "test"]
    elif fw == "dotnet":
        argv = ["dotnet", "test"]
    elif fw == "go":
        argv = ["go", "test", "./..."]
    else:
        raise ValueError(f"Unsupported unit test framework: {framework}")

    cmd_rec = command_manager.execute(project_id, argv, approved=True, task_id=task_id)
    parsed = parse_test_output(framework, cmd_rec.get("stdout", ""), cmd_rec.get("stderr", ""), cmd_rec.get("exit_code"))
    return save_test_result(
        project_id,
        task_id=task_id,
        framework=parsed["framework"],
        command=" ".join(argv),
        status=parsed["status"],
        passed_count=parsed["passed_count"],
        failed_count=parsed["failed_count"],
        skipped_count=parsed["skipped_count"],
        duration_ms=cmd_rec.get("duration_ms", 0),
        output=parsed["output"],
        summary=parsed["summary"],
    )
