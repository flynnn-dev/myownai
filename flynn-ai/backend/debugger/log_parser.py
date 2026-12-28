"""Workspace log parser (Laravel, Python, Node/build logs) with secret redaction."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from workspace.permission_manager import is_secret_path, redact_secrets

_KNOWN_LOG_PATHS = (
    "storage/logs/laravel.log",
    "logs/error.log",
    "logs/app.log",
    "data/logs/flynn.log",
)


def read_error_logs(
    project_root: Path,
    *,
    error_text: str | None = None,
    max_chars: int = 8000,
) -> dict[str, Any]:
    """Gather recent error log lines from provided text and/or safe workspace log files."""
    sources: list[dict[str, str]] = []
    chunks: list[str] = []

    if error_text and error_text.strip():
        cleaned = redact_secrets(error_text.strip())[-max_chars:]
        sources.append({"source": "provided_error", "preview": cleaned[:300]})
        chunks.append(cleaned)

    for rel in _KNOWN_LOG_PATHS:
        cand = (project_root / rel).resolve()
        if project_root.resolve() not in cand.parents or not cand.is_file() or is_secret_path(rel):
            continue
        try:
            text = cand.read_text(encoding="utf-8", errors="replace")
            tail = redact_secrets(text[-4000:])
            if tail.strip():
                sources.append({"source": rel, "preview": tail[-300:]})
                chunks.append(f"[LOG: {rel}]\n{tail}")
        except OSError:
            continue

    combined = "\n\n".join(chunks)[-max_chars:]
    return {"sources": sources, "combined_text": combined}
