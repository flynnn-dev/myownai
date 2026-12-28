"""Targeted surrounding-code loader for stack trace frames."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from debugger.log_parser import read_error_logs
from debugger.stack_trace import parse_stack_trace
from workspace.file_reader import read_file


def analyze_error_context(
    project_root: Path,
    *,
    error_text: str | None = None,
    target_files: list[str] | None = None,
) -> dict[str, Any]:
    logs = read_error_logs(project_root, error_text=error_text)
    trace = parse_stack_trace(logs["combined_text"], project_root)

    snippets: list[dict[str, Any]] = []
    loaded: set[str] = set()

    for frame in trace["frames"][:5]:
        rel = frame["rel_path"]
        if rel in loaded:
            continue
        line = max(1, int(frame["line"] or 1))
        try:
            fdata = read_file(project_root, rel, start_line=max(1, line - 25), end_line=line + 25, redact=True)
            snippets.append({
                "rel_path": rel,
                "line": line,
                "detail": frame["detail"],
                "content": fdata["content"],
            })
            loaded.add(rel)
        except Exception:
            continue

    for rel in (target_files or [])[:3]:
        if rel in loaded:
            continue
        try:
            fdata = read_file(project_root, rel, start_line=1, end_line=100, redact=True)
            snippets.append({"rel_path": rel, "line": 1, "detail": "user-specified", "content": fdata["content"]})
            loaded.add(rel)
        except Exception:
            continue

    return {
        "log_sources": logs["sources"],
        "error_text": logs["combined_text"],
        "exception_type": trace["exception_type"],
        "exception_message": trace["exception_message"],
        "frames": trace["frames"],
        "snippets": snippets,
    }
