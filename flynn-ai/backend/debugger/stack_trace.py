"""Stack trace & compiler error parser for Python, PHP/Laravel, TypeScript & JavaScript."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_PY_FRAME_RE = re.compile(r'File\s+"([^"]+)",\s+line\s+(\d+)(?:,\s+in\s+([^\r\n]+))?')
_PHP_FRAME_RE = re.compile(r"(?:in\s+|#\d+\s+)([A-Za-z0-9_./\\:-]+\.php)(?:\((\d+)\)|\s+on\s+line\s+(\d+))")
_TS_ERR_RE = re.compile(r"([A-Za-z0-9_./\\-]+\.(?:tsx?|jsx?|mjs|vue))\((\d+),(\d+)\):\s+error\s+(TS\d+):\s+([^\r\n]+)")
_COLON_ERR_RE = re.compile(r"([A-Za-z0-9_./\\-]+\.(?:py|tsx?|jsx?|php|js|go|cs)):(\d+)(?::(\d+))?:\s*([^\r\n]+)")
_EXCEPTION_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9_]*(?:Error|Exception|Failure|Fault)|TS\d{4}|Fatal error|Parse error)\b[:\s]*([^\r\n]{0,240})"
)


def _to_workspace_rel(raw_path: str, project_root: Path) -> str | None:
    root = project_root.resolve()
    cleaned = raw_path.strip().replace("\\", "/")
    try:
        cand = Path(cleaned)
        resolved = cand.resolve() if cand.is_absolute() else (root / cleaned).resolve()
        if resolved.is_file() and (resolved == root or root in resolved.parents):
            return str(resolved.relative_to(root)).replace("\\", "/")
    except Exception:
        return None
    return None


def parse_stack_trace(text: str, project_root: Path) -> dict[str, Any]:
    frames: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    def _add(raw_file: str, line_no: int, message: str = "", lang: str = "unknown") -> None:
        rel = _to_workspace_rel(raw_file, project_root)
        if not rel:
            return
        key = (rel, line_no)
        if key in seen:
            return
        seen.add(key)
        frames.append({"rel_path": rel, "line": line_no, "detail": message.strip()[:200], "language": lang})

    for m in _PY_FRAME_RE.finditer(text or ""):
        _add(m.group(1), int(m.group(2)), m.group(3) or "", "Python")
    for m in _PHP_FRAME_RE.finditer(text or ""):
        ln = int(m.group(2) or m.group(3) or 1)
        _add(m.group(1), ln, "", "PHP")
    for m in _TS_ERR_RE.finditer(text or ""):
        _add(m.group(1), int(m.group(2)), f"{m.group(4)}: {m.group(5)}", "TypeScript")
    for m in _COLON_ERR_RE.finditer(text or ""):
        _add(m.group(1), int(m.group(2)), m.group(4) or "", "Source")

    exc_type = "UnknownError"
    exc_message = ""
    exc_matches = list(_EXCEPTION_RE.finditer(text or ""))
    if exc_matches:
        last = exc_matches[-1]
        exc_type = last.group(1)
        exc_message = last.group(2).strip()

    return {
        "exception_type": exc_type,
        "exception_message": exc_message,
        "frames": frames[:12],
    }
