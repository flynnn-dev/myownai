"""Test output parsers and SQLite persistence for test & build validation reports."""
from __future__ import annotations

import re
from typing import Any

from database import db, utcnow
from workspace.permission_manager import redact_secrets


def parse_test_output(framework: str, stdout: str, stderr: str, exit_code: int | None) -> dict[str, Any]:
    """Parse real test/build output into structured counts without ever fabricating success."""
    combined = redact_secrets(((stdout or "") + "\n" + (stderr or "")).strip())
    passed = 0
    failed = 0
    skipped = 0
    failures: list[str] = []

    fw = framework.lower()
    if "unittest" in fw:
        m_ran = re.search(r"Ran\s+(\d+)\s+test", combined)
        total = int(m_ran.group(1)) if m_ran else 0
        m_fail = re.search(r"failures=(\d+)", combined)
        m_err = re.search(r"errors=(\d+)", combined)
        m_skip = re.search(r"skipped=(\d+)", combined)
        failed = (int(m_fail.group(1)) if m_fail else 0) + (int(m_err.group(1)) if m_err else 0)
        skipped = int(m_skip.group(1)) if m_skip else 0
        passed = max(0, total - failed - skipped)
        failures = [line.strip() for line in combined.splitlines() if line.startswith(("FAIL:", "ERROR:"))][:15]
    elif "pytest" in fw:
        m_p = re.search(r"(\d+)\s+passed", combined)
        m_f = re.search(r"(\d+)\s+failed", combined)
        m_e = re.search(r"(\d+)\s+error", combined)
        m_s = re.search(r"(\d+)\s+skipped", combined)
        passed = int(m_p.group(1)) if m_p else 0
        failed = (int(m_f.group(1)) if m_f else 0) + (int(m_e.group(1)) if m_e else 0)
        skipped = int(m_s.group(1)) if m_s else 0
        failures = [line.strip() for line in combined.splitlines() if line.startswith("FAILED ")][:15]
    elif fw in ("vitest", "jest", "npm-test"):
        m_p = re.search(r"(\d+)\s+passed", combined, re.IGNORECASE)
        m_f = re.search(r"(\d+)\s+failed", combined, re.IGNORECASE)
        m_s = re.search(r"(\d+)\s+skipped", combined, re.IGNORECASE)
        passed = int(m_p.group(1)) if m_p else 0
        failed = int(m_f.group(1)) if m_f else 0
        skipped = int(m_s.group(1)) if m_s else 0
        failures = [line.strip() for line in combined.splitlines() if "FAIL" in line or "×" in line][:15]
    elif fw in ("phpunit", "pest", "laravel"):
        m_ok = re.search(r"OK\s*\((\d+)\s+test", combined)
        m_p = re.search(r"(\d+)\s+passed", combined, re.IGNORECASE)
        m_f = re.search(r"(\d+)\s+failed|Failures:\s*(\d+)", combined, re.IGNORECASE)
        if m_ok:
            passed = int(m_ok.group(1))
        elif m_p:
            passed = int(m_p.group(1))
        if m_f:
            failed = int(m_f.group(1) or m_f.group(2) or 0)
    else:
        # Build / typecheck / lint validators
        err_lines = [
            ln.strip()
            for ln in combined.splitlines()
            if re.search(r"(error TS\d+|SyntaxError|Parse error|ERROR|failed|×)", ln, re.IGNORECASE)
        ]
        if exit_code == 0:
            passed = 1
        else:
            failed = max(1, len(err_lines))
            failures = err_lines[:15]

    status = "passed" if exit_code == 0 else "failed"
    summary = (
        f"{framework}: {status.upper()} "
        f"(passed={passed}, failed={failed}, skipped={skipped}, exit={exit_code})"
    )
    return {
        "framework": framework,
        "status": status,
        "passed_count": passed,
        "failed_count": failed,
        "skipped_count": skipped,
        "failures": failures,
        "output": combined[:60000],
        "summary": summary,
    }


def save_test_result(
    project_id: int,
    *,
    task_id: int | None = None,
    framework: str,
    command: str,
    status: str,
    passed_count: int,
    failed_count: int,
    skipped_count: int,
    duration_ms: int,
    output: str,
    summary: str,
) -> dict[str, Any]:
    now = utcnow()
    cur = db.execute(
        "INSERT INTO test_results(project_id, task_id, framework, command, status, passed_count, failed_count, "
        "skipped_count, duration_ms, output, summary, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            project_id,
            task_id,
            framework,
            command[:500],
            status,
            passed_count,
            failed_count,
            skipped_count,
            duration_ms,
            redact_secrets(output)[:60000],
            summary[:1000],
            now,
        ),
    )
    return db.query_one("SELECT * FROM test_results WHERE id=?", (cur.lastrowid,)) or {}


def list_results(project_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
    if project_id is not None:
        return db.query("SELECT * FROM test_results WHERE project_id=? ORDER BY id DESC LIMIT ?", (project_id, limit))
    return db.query("SELECT * FROM test_results ORDER BY id DESC LIMIT ?", (limit,))
