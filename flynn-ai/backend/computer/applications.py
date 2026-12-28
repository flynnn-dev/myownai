"""Allowlisted application launcher.

Only the applications defined in ALLOWED_APPS can ever be started. Executables
are resolved to fixed, known paths - nothing the AI writes is passed to a shell.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from computer import windows

SYSTEM_ROOT = Path(os.environ.get("SystemRoot", r"C:\Windows"))
SYSTEM32 = SYSTEM_ROOT / "System32"
WINDOWS_APPS = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WindowsApps"
PROGRAM_FILES = [Path(os.environ.get(v, d)) for v, d in
                 (("ProgramFiles", r"C:\Program Files"), ("ProgramFiles(x86)", r"C:\Program Files (x86)"))]


@dataclass(frozen=True)
class AppSpec:
    key: str
    label: str
    candidates: tuple[Path, ...]
    which: str
    window_classes: frozenset[str] = field(default_factory=frozenset)
    title_keywords: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    args: tuple[str, ...] = ()

    def resolve(self) -> Path | None:
        for path in self.candidates:
            if path and path.exists():
                return path
        found = shutil.which(self.which)
        return Path(found) if found else None

    def matches(self, info: windows.WindowInfo) -> bool:
        if info.class_name in self.window_classes:
            return True
        title = info.title.lower()
        return any(kw in title for kw in self.title_keywords)


ALLOWED_APPS: dict[str, AppSpec] = {
    "notepad": AppSpec(
        "notepad", "Notepad",
        (SYSTEM32 / "notepad.exe", SYSTEM_ROOT / "notepad.exe", WINDOWS_APPS / "notepad.exe"),
        "notepad.exe", frozenset({"Notepad"}), ("notepad",), ("text editor", "notes"),
    ),
    "calculator": AppSpec(
        "calculator", "Calculator",
        (SYSTEM32 / "calc.exe",),
        "calc.exe", frozenset(), ("calculator",), ("calc",),
    ),
    "explorer": AppSpec(
        "explorer", "File Explorer",
        (SYSTEM_ROOT / "explorer.exe",),
        "explorer.exe", frozenset({"CabinetWClass"}), (), ("file explorer", "files", "file manager", "windows explorer"),
    ),
    "chrome": AppSpec(
        "chrome", "Google Chrome",
        tuple(base / "Google" / "Chrome" / "Application" / "chrome.exe" for base in PROGRAM_FILES)
        + (Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",),
        "chrome.exe", frozenset(), ("google chrome",), ("google chrome", "browser", "google"),
        ("--new-window",),
    ),
    "paint": AppSpec(
        "paint", "Paint",
        (SYSTEM32 / "mspaint.exe", WINDOWS_APPS / "mspaint.exe"),
        "mspaint.exe", frozenset({"MSPaintApp"}), ("- paint", "paint"), ("mspaint", "ms paint"),
    ),
}


def resolve_app_name(name) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Application name is required.")
    n = name.strip().lower().removesuffix(".exe")
    if n in ALLOWED_APPS:
        return n
    for key, spec in ALLOWED_APPS.items():
        if n == spec.label.lower() or n in spec.aliases:
            return key
    allowed = ", ".join(ALLOWED_APPS)
    raise ValueError(f"'{name}' is not an allowed application. Allowed: {allowed}.")


def available_apps() -> list[dict]:
    return [{"key": k, "label": s.label, "installed": s.resolve() is not None} for k, s in ALLOWED_APPS.items()]


def open_app(name: str, timeout: float = 12.0, reuse_after: float = 3.0) -> tuple[str, windows.WindowInfo | None, bool]:
    """Launch an allowlisted app, wait for its window and focus it.

    Returns (human-readable result, the app window if found, whether it is focused).
    """
    key = resolve_app_name(name)
    spec = ALLOWED_APPS[key]
    exe = spec.resolve()
    if exe is None:
        raise FileNotFoundError(f"{spec.label} is not installed on this computer.")

    before = {w.hwnd for w in windows.list_windows()}
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(exe), *spec.args], shell=False, close_fds=True, creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    started = time.time()
    target: windows.WindowInfo | None = None
    while time.time() - started < timeout:
        current = windows.list_windows()
        new = [w for w in current if w.hwnd not in before and not windows.is_dashboard(w) and spec.matches(w)]
        if new:
            target = new[0]
            break
        if time.time() - started >= reuse_after:
            existing = [w for w in current if not windows.is_dashboard(w) and spec.matches(w)]
            if existing:  # single-instance apps (e.g. Calculator) reuse their window
                target = existing[0]
                break
        time.sleep(0.25)

    if target is None:
        return f"Started {spec.label}, but its window did not appear within {timeout:.0f}s.", None, False

    time.sleep(0.4)  # let the window finish initialising before giving it focus
    focused = windows.focus_window(target.hwnd)
    if not focused:
        return f"Opened {spec.label}, but Windows refused to focus it.", target, False
    return f"Opened {spec.label} and focused its window \"{target.title}\".", target, True
