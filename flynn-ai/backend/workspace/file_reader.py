"""Safe workspace file reader and code search with secret redaction."""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any

from config import config
from workspace.permission_manager import is_secret_path, redact_secrets, resolve_workspace_path
from workspace.workspace_scanner import IGNORED_DIRS, detect_language


def _looks_binary(sample: bytes) -> bool:
    return b"\x00" in sample[:4096]


def read_file(
    project_root: Path,
    rel_path: str,
    *,
    start_line: int | None = None,
    end_line: int | None = None,
    redact: bool = True,
) -> dict[str, Any]:
    """Read a text file inside an authorized project workspace."""
    target = resolve_workspace_path(project_root, rel_path, allow_missing=False, allow_secret=False)
    if not target.is_file():
        raise ValueError(f"Path is not a file: '{rel_path}'.")

    size = target.stat().st_size
    if size > config.dev_max_file_bytes:
        raise ValueError(
            f"File '{rel_path}' ({size} bytes) exceeds max readable limit ({config.dev_max_file_bytes} bytes)."
        )

    raw = target.read_bytes()
    if _looks_binary(raw):
        raise ValueError(f"File '{rel_path}' appears to be binary and cannot be read as source code.")

    text = raw.decode("utf-8", errors="replace")
    sha = hashlib.sha256(raw).hexdigest()[:32]
    lines = text.splitlines()
    total_lines = len(lines)

    truncated = False
    if start_line is not None or end_line is not None:
        s = max(1, int(start_line or 1))
        e = min(total_lines, int(end_line or total_lines))
        selected = lines[s - 1 : e]
        out_text = "\n".join(selected)
        truncated = (s > 1) or (e < total_lines)
    else:
        out_text = text

    if redact:
        out_text = redact_secrets(out_text)

    norm = str(target.relative_to(project_root.resolve())).replace("\\", "/")
    return {
        "rel_path": norm,
        "language": detect_language(norm),
        "content": out_text,
        "total_lines": total_lines,
        "size_bytes": size,
        "sha256": sha,
        "truncated": truncated,
    }


def search_code(
    project_root: Path,
    query: str,
    *,
    is_regex: bool = False,
    max_results: int = 50,
) -> list[dict[str, Any]]:
    """Search non-secret, non-binary files inside project_root."""
    q = (query or "").strip()
    if not q:
        return []
    if is_regex:
        pattern = re.compile(q, re.IGNORECASE)
    else:
        pattern = re.compile(re.escape(q), re.IGNORECASE)

    root = project_root.resolve()
    hits: list[dict[str, Any]] = []
    for cur_root, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d not in IGNORED_DIRS and not (Path(cur_root) / d).is_symlink()
        )
        for fname in sorted(filenames):
            if len(hits) >= max_results:
                return hits
            fpath = Path(cur_root) / fname
            if fpath.is_symlink():
                continue
            rel = str(fpath.relative_to(root)).replace("\\", "/")
            if is_secret_path(rel):
                continue
            try:
                if fpath.stat().st_size > 262_144:
                    continue
                raw = fpath.read_bytes()
            except OSError:
                continue
            if _looks_binary(raw):
                continue
            text = raw.decode("utf-8", errors="replace")
            for idx, line in enumerate(text.splitlines(), start=1):
                if pattern.search(line):
                    hits.append({
                        "rel_path": rel,
                        "line": idx,
                        "preview": redact_secrets(line.strip()[:220]),
                    })
                    if len(hits) >= max_results:
                        return hits
    return hits
