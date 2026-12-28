"""Desktop application & safe file verification for Stage 2."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import psutil

from computer import applications, windows
from config import config


def resolve_safe_path(raw_path: str) -> Path:
    """Resolve user-space file paths (Desktop/Documents/Downloads/project) and block system paths."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("File path is required.")
    raw = raw_path.strip().strip('"').strip("'")
    expanded = os.path.expandvars(raw)
    low = expanded.lower().replace("\\", "/")
    home = Path.home()

    if low.startswith("~/"):
        candidate = (home / expanded[2:]).resolve()
    elif low.startswith("desktop/"):
        candidate = (home / "Desktop" / expanded[len("desktop/"):]).resolve()
    elif low.startswith("documents/"):
        candidate = (home / "Documents" / expanded[len("documents/"):]).resolve()
    elif low.startswith("downloads/"):
        candidate = (home / "Downloads" / expanded[len("downloads/"):]).resolve()
    else:
        p = Path(expanded).expanduser()
        candidate = (home / "Desktop" / p).resolve() if not p.is_absolute() else p.resolve()

    if not any(candidate == root or root in candidate.parents for root in config.safe_file_roots):
        allowed = ", ".join(str(r) for r in config.safe_file_roots)
        raise PermissionError(f"Path '{candidate}' is outside allowed user folders ({allowed}).")
    return candidate


def verify_app_open(app_or_title: str) -> dict:
    """Check whether an app window or process is open."""
    key = None
    try:
        key = applications.resolve_app_name(app_or_title)
        spec = applications.ALLOWED_APPS[key]
    except ValueError:
        spec = None

    for w in windows.list_windows():
        if windows.is_dashboard(w):
            continue
        if spec and spec.matches(w):
            return {"verified": True, "method": "window", "window": w.to_dict(),
                    "detail": f"{spec.label} window is open (\"{w.title}\")."}
        if app_or_title.lower() in w.title.lower():
            return {"verified": True, "method": "window", "window": w.to_dict(),
                    "detail": f"Window \"{w.title}\" is open."}

    # Process check fallback (e.g. UWP/minimized/headless environment check)
    target_exe = (spec.which if spec else app_or_title).lower()
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            pname = (proc.info.get("name") or "").lower()
            if pname and (pname == target_exe or target_exe.removesuffix(".exe") in pname):
                return {"verified": True, "method": "process", "pid": proc.info["pid"],
                        "detail": f"Process {proc.info['name']} (PID {proc.info['pid']}) is running."}
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return {"verified": False, "detail": f"Application '{app_or_title}' does not appear to be open."}


def verify_window_title(substring: str) -> dict:
    win = windows.find_window(substring)
    if win:
        return {"verified": True, "window": win.to_dict(), "detail": f"Found window \"{win.title}\"."}
    return {"verified": False, "detail": f"No visible window containing '{substring}'."}


def verify_file_exists(raw_path: str, min_bytes: int = 0, contains: str | None = None) -> dict:
    path = resolve_safe_path(raw_path)
    if not path.exists() or not path.is_file():
        return {"verified": False, "path": str(path), "detail": f"File not found: {path}"}
    stat = path.stat()
    if stat.st_size < min_bytes:
        return {"verified": False, "path": str(path), "size": stat.st_size,
                "detail": f"File exists at {path} but is smaller than {min_bytes} bytes ({stat.st_size} bytes)."}
    if contains:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            return {"verified": False, "path": str(path), "detail": f"Could not read {path}: {exc}"}
        if contains not in text:
            return {"verified": False, "path": str(path), "size": stat.st_size,
                    "detail": f"File exists at {path}, but expected content was not found."}
    modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
    return {
        "verified": True,
        "path": str(path),
        "size": stat.st_size,
        "modified_at": modified,
        "detail": f"Verified file exists at {path} ({stat.st_size} bytes).",
    }
