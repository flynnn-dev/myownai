"""Build, TypeScript, ESLint, Python AST & PHP syntax validation."""
from __future__ import annotations

import ast
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

from terminal.command_manager import command_manager
from testing.test_report import parse_test_output, save_test_result
from workspace.permission_manager import is_secret_path
from workspace.workspace_scanner import IGNORED_DIRS


def validate_python_syntax(project_id: int, project_root: Path, *, task_id: int | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    checked = 0
    errors: list[str] = []
    for cur_root, dirnames, filenames in os.walk(project_root):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
        for fname in filenames:
            if not fname.endswith(".py"):
                continue
            fpath = Path(cur_root) / fname
            rel = str(fpath.relative_to(project_root)).replace("\\", "/")
            if is_secret_path(rel):
                continue
            checked += 1
            try:
                src = fpath.read_text(encoding="utf-8", errors="replace")
                ast.parse(src, filename=rel)
            except SyntaxError as exc:
                errors.append(f"{rel}:{exc.lineno}: SyntaxError: {exc.msg}")

    dur = int((time.perf_counter() - started) * 1000)
    status = "passed" if not errors else "failed"
    return save_test_result(
        project_id,
        task_id=task_id,
        framework="python-syntax",
        command="ast.parse (*.py)",
        status=status,
        passed_count=checked - len(errors),
        failed_count=len(errors),
        skipped_count=0,
        duration_ms=dur,
        output="\n".join(errors) if errors else f"Validated syntax across {checked} Python file(s).",
        summary=f"python-syntax: {status.upper()} ({checked - len(errors)}/{checked} valid)",
    )


def validate_builds(project_id: int, project_root: Path, *, task_id: int | None = None) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    # 1. Node / TypeScript / Vite / ESLint
    pkg_file = project_root / "package.json"
    if pkg_file.is_file():
        try:
            scripts = (json.loads(pkg_file.read_text(encoding="utf-8"))).get("scripts") or {}
        except Exception:
            scripts = {}
        node_modules_present = (project_root / "node_modules").is_dir()
        if not node_modules_present:
            results.append(
                save_test_result(
                    project_id,
                    task_id=task_id,
                    framework="npm-build",
                    command="npm run build",
                    status="skipped",
                    passed_count=0,
                    failed_count=0,
                    skipped_count=1,
                    duration_ms=0,
                    output="node_modules is not installed yet. Run approved 'npm install' before running build/typecheck.",
                    summary="npm-build skipped: dependencies not installed (run npm install first).",
                )
            )
        else:
            if "typecheck" in scripts:
                rec = command_manager.execute(project_id, ["npm", "run", "typecheck"], approved=True, task_id=task_id)
                p = parse_test_output("typescript", rec.get("stdout", ""), rec.get("stderr", ""), rec.get("exit_code"))
                results.append(save_test_result(
                    project_id, task_id=task_id, framework="typescript", command="npm run typecheck",
                    status=p["status"], passed_count=p["passed_count"], failed_count=p["failed_count"],
                    skipped_count=0, duration_ms=rec.get("duration_ms", 0), output=p["output"], summary=p["summary"],
                ))
            if "lint" in scripts:
                rec = command_manager.execute(project_id, ["npm", "run", "lint"], approved=True, task_id=task_id)
                p = parse_test_output("eslint", rec.get("stdout", ""), rec.get("stderr", ""), rec.get("exit_code"))
                results.append(save_test_result(
                    project_id, task_id=task_id, framework="eslint", command="npm run lint",
                    status=p["status"], passed_count=p["passed_count"], failed_count=p["failed_count"],
                    skipped_count=0, duration_ms=rec.get("duration_ms", 0), output=p["output"], summary=p["summary"],
                ))
            if "build" in scripts:
                rec = command_manager.execute(project_id, ["npm", "run", "build"], approved=True, task_id=task_id)
                p = parse_test_output("build", rec.get("stdout", ""), rec.get("stderr", ""), rec.get("exit_code"))
                results.append(save_test_result(
                    project_id, task_id=task_id, framework="build", command="npm run build",
                    status=p["status"], passed_count=p["passed_count"], failed_count=p["failed_count"],
                    skipped_count=0, duration_ms=rec.get("duration_ms", 0), output=p["output"], summary=p["summary"],
                ))

    # 2. Python syntax validation if .py files exist
    has_py = any(project_root.glob("*.py")) or any((project_root / "src").glob("**/*.py")) if (project_root / "src").is_dir() else any(project_root.glob("*.py"))
    if has_py:
        results.append(validate_python_syntax(project_id, project_root, task_id=task_id))

    # 3. PHP lint if .php files exist & php installed
    php_files = list(project_root.glob("*.php"))
    if (project_root / "routes").is_dir():
        php_files.extend((project_root / "routes").glob("*.php"))
    if php_files and shutil.which("php"):
        errors = []
        started = time.perf_counter()
        for pf in php_files[:20]:
            rel = str(pf.relative_to(project_root)).replace("\\", "/")
            rec = command_manager.execute(project_id, ["php", "-l", rel], approved=True, task_id=task_id)
            if rec.get("exit_code") != 0:
                errors.append(rec.get("stderr") or rec.get("stdout") or f"Lint failed: {rel}")
        dur = int((time.perf_counter() - started) * 1000)
        st = "passed" if not errors else "failed"
        results.append(save_test_result(
            project_id, task_id=task_id, framework="php-lint", command="php -l",
            status=st, passed_count=len(php_files[:20]) - len(errors), failed_count=len(errors),
            skipped_count=0, duration_ms=dur,
            output="\n".join(errors) if errors else f"Linted {len(php_files[:20])} PHP file(s) with no syntax errors.",
            summary=f"php-lint: {st.upper()} ({len(php_files[:20]) - len(errors)}/{len(php_files[:20])})",
        ))

    return results
