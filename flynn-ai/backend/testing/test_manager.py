"""Unified test framework detector & runner coordinator."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from database import db
from testing import build_validator, integration_tests, test_report, unit_tests
from workspace.manager import workspace_manager


def detect_frameworks(project_root: Path) -> list[str]:
    """Detect actually available test/build frameworks in the project directory."""
    found: list[str] = []

    # Python
    has_py_tests = bool(list(project_root.glob("test_*.py")) or list(project_root.glob("tests/**/test_*.py")))
    if (project_root / "pytest.ini").is_file() or (project_root / "conftest.py").is_file():
        if shutil.which("pytest"):
            found.append("pytest")
    if has_py_tests:
        found.append("unittest")

    # JavaScript / TypeScript
    pkg = project_root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8", errors="replace"))
            deps = {**(data.get("dependencies") or {}), **(data.get("devDependencies") or {})}
            scripts = data.get("scripts") or {}
            if "vitest" in deps:
                found.append("vitest")
            if "jest" in deps:
                found.append("jest")
            if "test" in scripts and "vitest" not in found and "jest" not in found:
                found.append("npm-test")
        except Exception:
            pass

    # PHP / Laravel
    if (project_root / "artisan").is_file() and shutil.which("php"):
        found.append("laravel")

    # .NET / Go
    if any(project_root.glob("*.csproj")) and shutil.which("dotnet"):
        found.append("dotnet")
    if (project_root / "go.mod").is_file() and shutil.which("go"):
        found.append("go")

    return found


def run_tests(
    project_id: int,
    *,
    framework: str | None = None,
    scope: str = "all",  # unit | integration | build | all
    task_id: int | None = None,
) -> dict[str, Any]:
    root = workspace_manager.project_root(project_id)
    detected = detect_frameworks(root)
    results: list[dict[str, Any]] = []

    if scope in ("unit", "all"):
        targets = [framework] if framework else detected
        for fw in targets:
            if fw:
                try:
                    results.append(unit_tests.run_unit_suite(project_id, root, fw, task_id=task_id))
                except Exception as exc:
                    results.append(test_report.save_test_result(
                        project_id, task_id=task_id, framework=fw, command=fw,
                        status="failed", passed_count=0, failed_count=1, skipped_count=0,
                        duration_ms=0, output=str(exc), summary=f"{fw}: ERROR ({exc})",
                    ))

    if scope == "integration":
        results.append(integration_tests.run_integration_suite(project_id, root, task_id=task_id))

    if scope in ("build", "all"):
        results.extend(build_validator.validate_builds(project_id, root, task_id=task_id))

    passed = sum(r.get("passed_count", 0) for r in results)
    failed = sum(r.get("failed_count", 0) for r in results)
    skipped = sum(r.get("skipped_count", 0) for r in results)
    if any(r["status"] == "failed" for r in results):
        overall = "failed"
    elif any(r["status"] == "passed" for r in results):
        overall = "passed"
    else:
        overall = "skipped"

    db.audit("dev_tests_run", project_id=project_id, scope=scope, overall=overall, passed=passed, failed=failed)
    return {
        "project_id": project_id,
        "scope": scope,
        "detected_frameworks": detected,
        "overall_status": overall,
        "passed_count": passed,
        "failed_count": failed,
        "skipped_count": skipped,
        "results": results,
    }


def list_test_history(project_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
    return test_report.list_results(project_id=project_id, limit=limit)
